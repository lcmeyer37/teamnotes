from flask import g

from .extensions import db
from .models import AuditLog


def record(action, resource_type, resource_id=None, **detail):
    """Stage an audit row in the *current* transaction: it commits or rolls back
    together with the change it describes, so the log can't drift from reality."""
    actor = getattr(g, "user", None)
    db.session.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            detail=detail,
        )
    )
