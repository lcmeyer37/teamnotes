"""Authorization: every check is (resource, action) -> scope, then scope -> object.

A user's role grants at most one scope per (resource, action):
    global  any object
    team    objects belonging to a team the user is a member of
    self    objects the user *is* (users) or created (notes)

Two questions are answered separately:
    1. `require()`   - may this user do <action> on <resource> at all?   no -> 403
    2. `in_scope()`  - does this particular object fall inside the scope?
       For reads, an out-of-scope object is reported as 404 so the API
       never confirms that an ID exists to someone who cannot see it.
"""
from sqlalchemy import false, or_, select

from .errors import APIError
from .extensions import db
from .models import Note, Team, TeamMembership, User


def granted_scope(user, resource, action):
    for p in user.role.permissions:
        if p.resource == resource and p.action == action:
            return p.scope
    return None


def require(user, resource, action):
    scope = granted_scope(user, resource, action)
    if scope is None:
        raise APIError(403, "forbidden", f"You do not have '{action}' permission on {resource}.")
    return scope


def in_scope(user, resource, scope, obj):
    if scope == "global":
        return True
    teams = user.team_ids
    if resource == "notes":
        if scope == "team":
            return obj.team_id in teams
        return obj.created_by == user.id
    if resource == "teams":
        # A team-scoped grant covers teams you belong to. A not-yet-created team
        # has no members, so team-scoped "create teams" never matches - by design.
        return scope == "team" and obj.id is not None and obj.id in teams
    if resource == "users":
        if obj.id == user.id:
            return True
        return scope == "team" and bool(teams & obj.team_ids)
    return False


def scope_filter(user, resource, scope):
    """SQL predicate equivalent of `in_scope`, for list endpoints (filter in the DB, not in Python)."""
    if scope == "global":
        return None
    teams = list(user.team_ids)
    if resource == "notes":
        return Note.team_id.in_(teams) if scope == "team" else Note.created_by == user.id
    if resource == "teams":
        return Team.id.in_(teams) if scope == "team" else false()
    if resource == "users":
        if scope == "self":
            return User.id == user.id
        teammates = select(TeamMembership.user_id).where(TeamMembership.team_id.in_(teams))
        return or_(User.id == user.id, User.id.in_(teammates))
    return false()


def load_readable(user, model, resource, obj_id):
    """Fetch an object the user may read, or raise 403 (no grant) / 404 (missing or out of scope)."""
    scope = require(user, resource, "read")
    obj = db.session.get(model, obj_id)
    if obj is None or not in_scope(user, resource, scope, obj):
        raise APIError(404, "not_found", f"{resource[:-1].capitalize()} {obj_id} not found.")
    return obj


def check(user, resource, action, obj):
    """Authorize a write against a specific (possibly transient) object; 403 if not allowed."""
    scope = require(user, resource, action)
    if not in_scope(user, resource, scope, obj):
        raise APIError(403, "forbidden", f"'{action}' on this {resource[:-1]} is outside your {scope} scope.")
    return scope
