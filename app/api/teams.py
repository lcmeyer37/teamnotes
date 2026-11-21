from flask import Blueprint, g, request

from .. import audit
from ..authz import check, load_readable, require
from ..errors import APIError
from ..extensions import db
from ..models import Note, Team, TeamMembership, User
from ..validation import Field, json_body, validate
from .common import paginate, respond, scoped

bp = Blueprint("teams", __name__, url_prefix="/teams")

SCHEMA = {"name": Field(str, min_len=1, max_len=120)}


def _name_free(name, exclude_id=None):
    other = db.session.scalar(db.select(Team).where(Team.name == name))
    if other is not None and other.id != exclude_id:
        raise APIError(409, "conflict", "A team with this name already exists.")


@bp.get("")
def list_teams():
    scope = require(g.user, "teams", "read")
    return paginate(scoped(db.select(Team).order_by(Team.id), g.user, "teams", scope), "teams")


@bp.post("")
def create_team():
    data = validate(json_body(), SCHEMA)
    team = Team(name=data["name"])
    check(g.user, "teams", "create", team)
    _name_free(team.name)
    db.session.add(team)
    db.session.flush()
    audit.record("team.create", "teams", team.id, name=team.name)
    db.session.commit()
    return respond("team", team.to_dict(), 201)


@bp.get("/<int:team_id>")
def get_team(team_id):
    return respond("team", load_readable(g.user, Team, "teams", team_id).to_dict())


@bp.route("/<int:team_id>", methods=["PUT", "PATCH"])
def update_team(team_id):
    team = load_readable(g.user, Team, "teams", team_id)
    check(g.user, "teams", "update", team)
    data = validate(json_body(), SCHEMA, partial=request.method == "PATCH")
    if "name" in data:
        _name_free(data["name"], exclude_id=team.id)
        audit.record("team.update", "teams", team.id, old_name=team.name, name=data["name"])
        team.name = data["name"]
    db.session.commit()
    return respond("team", team.to_dict())


@bp.delete("/<int:team_id>")
def delete_team(team_id):
    team = load_readable(g.user, Team, "teams", team_id)
    check(g.user, "teams", "delete", team)
    notes = db.session.scalar(db.select(db.func.count()).where(Note.team_id == team.id))
    if notes:
        raise APIError(409, "conflict", f"Team still owns {notes} note(s); move or delete them first.")
    audit.record("team.delete", "teams", team.id, name=team.name)
    db.session.delete(team)
    db.session.commit()
    return "", 204


# --- membership: a sub-resource of the team, governed by the team's grants ---

@bp.get("/<int:team_id>/members")
def list_members(team_id):
    team = load_readable(g.user, Team, "teams", team_id)
    stmt = db.select(User).join(TeamMembership).where(TeamMembership.team_id == team.id).order_by(User.id)
    # Roster is part of reading a team: expose identity only, not role/timestamps.
    return paginate(stmt, "members", lambda u: {"id": u.id, "name": u.name, "email": u.email})


@bp.put("/<int:team_id>/members/<int:user_id>")
def add_member(team_id, user_id):
    team = load_readable(g.user, Team, "teams", team_id)
    check(g.user, "teams", "update", team)
    user = db.session.get(User, user_id)
    if user is None:
        raise APIError(404, "not_found", f"User {user_id} not found.")
    if db.session.get(TeamMembership, (user.id, team.id)) is not None:
        return respond("membership", {"team_id": team.id, "user_id": user.id})  # idempotent
    db.session.add(TeamMembership(user_id=user.id, team_id=team.id))
    audit.record("team.member_add", "teams", team.id, user_id=user.id)
    db.session.commit()
    return respond("membership", {"team_id": team.id, "user_id": user.id}, 201)


@bp.delete("/<int:team_id>/members/<int:user_id>")
def remove_member(team_id, user_id):
    team = load_readable(g.user, Team, "teams", team_id)
    check(g.user, "teams", "update", team)
    membership = db.session.get(TeamMembership, (user_id, team.id))
    if membership is None:
        raise APIError(404, "not_found", f"User {user_id} is not a member of team {team.id}.")
    db.session.delete(membership)
    audit.record("team.member_remove", "teams", team.id, user_id=user_id)
    db.session.commit()
    return "", 204
