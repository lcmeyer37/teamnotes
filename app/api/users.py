from flask import Blueprint, g, request

from .. import audit
from ..auth import hash_password
from ..authz import check, granted_scope, load_readable, require
from ..errors import APIError
from ..extensions import db
from ..models import Role, User
from ..seed import get_role
from ..validation import EMAIL_RE, Field, json_body, validate
from .common import paginate, respond, scoped

bp = Blueprint("users", __name__, url_prefix="/users")

SCHEMA = {
    "name": Field(str, min_len=1, max_len=120),
    "email": Field(str, max_len=255, pattern=EMAIL_RE, msg="must be a valid email address"),
    "password": Field(str, min_len=8, max_len=256),
    "role": Field(str, required=False, max_len=50),
}


def _email_free(email, exclude_id=None):
    other = db.session.scalar(db.select(User).where(User.email == email))
    if other is not None and other.id != exclude_id:
        raise APIError(409, "conflict", "A user with this email already exists.")


def _resolve_role(name):
    role = get_role(name)
    if role is None:
        raise APIError(422, "validation_error", "Request body failed validation.",
                       {"role": f"unknown role '{name}'"})
    return role


@bp.get("")
def list_users():
    scope = require(g.user, "users", "read")
    return paginate(scoped(db.select(User).order_by(User.id), g.user, "users", scope), "users")


@bp.post("")
def create_user():
    data = validate(json_body(), SCHEMA)
    user = User(name=data["name"], email=data["email"].lower(),
                password_hash=hash_password(data["password"]),
                role=_resolve_role(data.get("role", "member")))
    check(g.user, "users", "create", user)
    _email_free(user.email)
    db.session.add(user)
    db.session.flush()
    audit.record("user.create", "users", user.id, email=user.email, role=user.role.name)
    db.session.commit()
    return respond("user", user.to_dict(), 201)


@bp.get("/<int:user_id>")
def get_user(user_id):
    return respond("user", load_readable(g.user, User, "users", user_id).to_dict())


@bp.route("/<int:user_id>", methods=["PUT", "PATCH"])
def update_user(user_id):
    user = load_readable(g.user, User, "users", user_id)
    check(g.user, "users", "update", user)
    # PUT replaces the profile (password optional: it is a credential, not profile data);
    # PATCH changes only what is sent.
    schema = dict(SCHEMA, password=Field(str, required=False, min_len=8, max_len=256))
    data = validate(json_body(), schema, partial=request.method == "PATCH")

    if "role" in data and data["role"] != user.role.name:
        # Changing a role is privilege management: it needs a *global* update grant,
        # otherwise "edit self" would let anyone promote themselves to admin.
        if granted_scope(g.user, "users", "update") != "global":
            raise APIError(403, "forbidden", "Only administrators can change roles.")
        if user.id == g.user.id:
            raise APIError(409, "conflict", "You cannot change your own role.")
        user.role = _resolve_role(data["role"])
    if "email" in data:
        _email_free(data["email"].lower(), exclude_id=user.id)
        user.email = data["email"].lower()
    if "name" in data:
        user.name = data["name"]
    if "password" in data:
        user.password_hash = hash_password(data["password"])

    changed = sorted(k if k != "password" else "password(redacted)" for k in data)
    audit.record("user.update", "users", user.id, fields=changed)
    db.session.commit()
    return respond("user", user.to_dict())


@bp.delete("/<int:user_id>")
def delete_user(user_id):
    user = load_readable(g.user, User, "users", user_id)
    check(g.user, "users", "delete", user)
    if user.id == g.user.id:
        raise APIError(409, "conflict", "You cannot delete your own account.")
    audit.record("user.delete", "users", user.id, email=user.email)
    db.session.delete(user)
    db.session.commit()
    return "", 204
