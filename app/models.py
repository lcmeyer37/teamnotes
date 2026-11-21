"""Database schema.

    roles ──< permissions          (role grants: resource × action → scope)
    roles ──< users
    users >──< teams               (via team_memberships)
    teams ──< notes                (every note belongs to exactly one team)
    users ──< notes.created_by
    users ──< audit_log.actor_id
"""
from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, UniqueConstraint

from .extensions import db

RESOURCES = ("users", "teams", "notes", "audit")
ACTIONS = ("read", "create", "update", "delete")
SCOPES = ("self", "team", "global")  # ordered narrowest → widest


def utcnow():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.isoformat() if dt else None


class Role(db.Model):
    __tablename__ = "roles"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    permissions = db.relationship(
        "Permission", back_populates="role", cascade="all, delete-orphan", lazy="selectin"
    )

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "permissions": sorted(
                (p.to_dict() for p in self.permissions),
                key=lambda p: (p["resource"], ACTIONS.index(p["action"])),
            ),
        }


class Permission(db.Model):
    """One grant: members of `role` may perform `action` on `resource` within `scope`."""

    __tablename__ = "permissions"

    id = db.Column(db.Integer, primary_key=True)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False)
    resource = db.Column(db.String(20), nullable=False)
    action = db.Column(db.String(10), nullable=False)
    scope = db.Column(db.String(10), nullable=False)
    role = db.relationship("Role", back_populates="permissions")

    __table_args__ = (
        # one scope per (role, resource, action) keeps resolution unambiguous
        UniqueConstraint("role_id", "resource", "action", name="uq_permission_grant"),
        CheckConstraint(f"resource IN {RESOURCES}", name="ck_permission_resource"),
        CheckConstraint(f"action IN {ACTIONS}", name="ck_permission_action"),
        CheckConstraint(f"scope IN {SCOPES}", name="ck_permission_scope"),
    )

    def to_dict(self):
        return {"resource": self.resource, "action": self.action, "scope": self.scope}


class TeamMembership(db.Model):
    __tablename__ = "team_memberships"

    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    team_id = db.Column(db.Integer, db.ForeignKey("teams.id", ondelete="CASCADE"), primary_key=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role_id = db.Column(db.Integer, db.ForeignKey("roles.id"), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    role = db.relationship("Role", lazy="joined")
    memberships = db.relationship(
        "TeamMembership", cascade="all, delete-orphan", passive_deletes=True, lazy="selectin"
    )

    @property
    def team_ids(self):
        return {m.team_id for m in self.memberships}

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "email": self.email,
            "role": self.role.name,
            "team_ids": sorted(self.team_ids),
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class Team(db.Model):
    __tablename__ = "teams"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    memberships = db.relationship(
        "TeamMembership", cascade="all, delete-orphan", passive_deletes=True
    )

    def to_dict(self):
        return {"id": self.id, "name": self.name, "created_at": _iso(self.created_at)}


class Note(db.Model):
    __tablename__ = "notes"

    id = db.Column(db.Integer, primary_key=True)
    # RESTRICT: deleting a team must never silently delete its notes.
    team_id = db.Column(
        db.Integer, db.ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    updated_by = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"))
    title = db.Column(db.String(200), nullable=False)
    # Free-form; the client may store an HTML/CSS/JS "artifact". The API never renders it.
    content = db.Column(db.Text, nullable=False, default="")
    version = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    # SQLAlchemy emits `UPDATE ... WHERE id = :id AND version = :old` and raises
    # StaleDataError if no row matched: the lost-update race is closed in the DB.
    __mapper_args__ = {"version_id_col": version}

    def to_dict(self):
        return {
            "id": self.id,
            "team_id": self.team_id,
            "title": self.title,
            "content": self.content,
            "version": self.version,
            "created_by": self.created_by,
            "updated_by": self.updated_by,
            "created_at": _iso(self.created_at),
            "updated_at": _iso(self.updated_at),
        }


class AuditLog(db.Model):
    __tablename__ = "audit_log"

    id = db.Column(db.Integer, primary_key=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(50), nullable=False)          # e.g. "note.update"
    resource_type = db.Column(db.String(20), nullable=False)   # e.g. "notes"
    resource_id = db.Column(db.Integer)
    detail = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, index=True)

    def to_dict(self):
        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "action": self.action,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "detail": self.detail,
            "created_at": _iso(self.created_at),
        }
