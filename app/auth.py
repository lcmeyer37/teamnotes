"""Stateless bearer tokens (JWT, HS256). The token only carries the user id;
the user and role are re-loaded on every request, so deleting a user or
changing their role takes effect immediately instead of at token expiry."""
from datetime import datetime, timezone

import jwt
from flask import Blueprint, current_app, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

from .errors import APIError
from .extensions import db
from .models import User
from .validation import Field, json_body, validate

bp = Blueprint("auth", __name__, url_prefix="/auth")

_DUMMY_HASH = None


def hash_password(raw):
    return generate_password_hash(raw, method=current_app.config["PASSWORD_HASH_METHOD"])


def issue_token(user):
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.id), "iat": now, "exp": now + current_app.config["TOKEN_TTL"]}
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def authenticate_request():
    """before_request hook: populate g.user from the bearer token, or 401."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        raise APIError(401, "unauthorized", "Missing bearer token.")
    try:
        payload = jwt.decode(header[7:], current_app.config["SECRET_KEY"], algorithms=["HS256"])
        user = db.session.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise APIError(401, "unauthorized", "Invalid or expired token.")
    if user is None:
        raise APIError(401, "unauthorized", "Invalid or expired token.")
    g.user = user


@bp.post("/login")
def login():
    global _DUMMY_HASH
    data = validate(json_body(), {"email": Field(str, max_len=255), "password": Field(str, max_len=256)})
    user = db.session.scalar(db.select(User).where(User.email == data["email"].lower()))
    if user is None:
        # Spend the same hashing time for unknown emails so response timing
        # doesn't reveal which accounts exist.
        _DUMMY_HASH = _DUMMY_HASH or hash_password("dummy-password")
        check_password_hash(_DUMMY_HASH, data["password"])
        raise APIError(401, "invalid_credentials", "Invalid email or password.")
    if not check_password_hash(user.password_hash, data["password"]):
        raise APIError(401, "invalid_credentials", "Invalid email or password.")
    ttl = current_app.config["TOKEN_TTL"]
    return jsonify(data={
        "access_token": issue_token(user), "token_type": "Bearer",
        "expires_in": int(ttl.total_seconds()), "user": user.to_dict(),
    })


@bp.get("/me")
def me():
    return jsonify(data={"user": g.user.to_dict(), "permissions": g.user.role.to_dict()["permissions"]})
