from flask import Blueprint, current_app, g, request
from sqlalchemy.orm.exc import StaleDataError

from .. import audit
from ..authz import check, load_readable, require
from ..errors import APIError
from ..extensions import db
from ..models import Note, Team
from ..validation import Field, json_body, validate
from .common import paginate, respond, scoped

bp = Blueprint("notes", __name__, url_prefix="/notes")


def _schema():
    return {
        "team_id": Field(int),
        "title": Field(str, min_len=1, max_len=200),
        "content": Field(str, required=False, max_len=current_app.config["NOTE_CONTENT_MAX"]),
    }


def _conflict(note):
    db.session.rollback()
    current = db.session.get(Note, note.id)
    return APIError(
        409, "version_conflict",
        "The note was changed by someone else since you loaded it. Reload and re-apply your edit.",
        {"current_version": current.version if current else None},
    )


@bp.get("")
def list_notes():
    scope = require(g.user, "notes", "read")
    where = []
    if (team_id := request.args.get("team_id")) is not None:
        if not team_id.isdigit():
            raise APIError(422, "validation_error", "Query parameter 'team_id' must be an integer.")
        where.append(Note.team_id == int(team_id))
    if q := request.args.get("q", "").strip():
        where.append(Note.title.ilike(f"%{q}%"))
    stmt = db.select(Note).order_by(Note.updated_at.desc(), Note.id.desc())
    return paginate(scoped(stmt, g.user, "notes", scope, where), "notes")


@bp.post("")
def create_note():
    data = validate(json_body(), _schema())
    note = Note(team_id=data["team_id"], title=data["title"], content=data.get("content", ""),
                created_by=g.user.id, updated_by=g.user.id)
    check(g.user, "notes", "create", note)
    if db.session.get(Team, note.team_id) is None:  # only reachable with a global grant
        raise APIError(422, "validation_error", "Request body failed validation.",
                       {"team_id": "team does not exist"})
    db.session.add(note)
    db.session.flush()
    audit.record("note.create", "notes", note.id, team_id=note.team_id, title=note.title)
    db.session.commit()
    return respond("note", note.to_dict(), 201)


@bp.get("/<int:note_id>")
def get_note(note_id):
    return respond("note", load_readable(g.user, Note, "notes", note_id).to_dict())


@bp.route("/<int:note_id>", methods=["PUT", "PATCH"])
def update_note(note_id):
    note = load_readable(g.user, Note, "notes", note_id)
    check(g.user, "notes", "update", note)
    schema = _schema()
    schema["version"] = Field(int)  # optimistic concurrency token, always required
    schema["team_id"].required = False  # PUT may omit team_id (keeps current team)
    data = validate(json_body(), schema, partial=request.method == "PATCH")
    if "version" not in data:
        raise APIError(422, "validation_error", "Request body failed validation.",
                       {"version": "is required"})
    if data["version"] != note.version:
        raise _conflict(note)

    if "team_id" in data and data["team_id"] != note.team_id:
        # Moving a note = deleting it from the old team and creating it in the new one.
        if db.session.get(Team, data["team_id"]) is None:
            raise APIError(422, "validation_error", "Request body failed validation.",
                           {"team_id": "team does not exist"})
        check(g.user, "notes", "create", Note(team_id=data["team_id"], created_by=note.created_by))
        note.team_id = data["team_id"]
    if "title" in data:
        note.title = data["title"]
    if request.method == "PUT":
        note.content = data.get("content", "")
    elif "content" in data:
        note.content = data["content"]
    note.updated_by = g.user.id

    audit.record("note.update", "notes", note.id, from_version=data["version"],
                 fields=sorted(k for k in data if k != "version"))
    try:
        db.session.commit()
    except StaleDataError:  # a concurrent writer won the race between our read and write
        raise _conflict(note)
    return respond("note", note.to_dict())


@bp.delete("/<int:note_id>")
def delete_note(note_id):
    note = load_readable(g.user, Note, "notes", note_id)
    check(g.user, "notes", "delete", note)
    audit.record("note.delete", "notes", note.id, team_id=note.team_id, title=note.title)
    db.session.delete(note)
    db.session.commit()
    return "", 204
