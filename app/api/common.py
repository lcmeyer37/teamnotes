from flask import current_app, jsonify
from sqlalchemy import func, select

from ..authz import scope_filter
from ..extensions import db
from ..validation import pagination


def paged_list(user, resource, scope, stmt, *, extra_where=()):
    """Run a scoped, paginated list query and return the standard envelope."""
    limit, offset = pagination(current_app.config["PAGE_MAX"])
    pred = scope_filter(user, resource, scope)
    if pred is not None:
        stmt = stmt.where(pred)
    for w in extra_where:
        stmt = stmt.where(w)
    total = db.session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    items = db.session.scalars(stmt.limit(limit).offset(offset)).all()
    return jsonify(items=[i.to_dict() for i in items], total=total, limit=limit, offset=offset)
