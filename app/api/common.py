"""Response envelopes. Every success response has the same shape:

    single object   {"data": {"note": {...}}}
    list            {"data": {"notes": [...]},
                     "metadata": {"page", "page_size", "pages", "total_objects"}}

Errors use {"error": {"code", "message", "details?"}} (see app/errors.py).
"""
import math

from flask import current_app, jsonify
from sqlalchemy import func, select

from ..authz import scope_filter
from ..extensions import db
from ..validation import pagination


def respond(key, value, status=200):
    return jsonify(data={key: value}), status


def scoped(stmt, user, resource, scope, extra_where=()):
    """Restrict a select to the caller's scope, in SQL, plus any extra filters."""
    pred = scope_filter(user, resource, scope)
    if pred is not None:
        stmt = stmt.where(pred)
    for w in extra_where:
        stmt = stmt.where(w)
    return stmt


def paginate(stmt, key, serialize=lambda obj: obj.to_dict()):
    """`?page=1&page_size=20` -> one page of `stmt`, translated to LIMIT/OFFSET in the DB."""
    page, page_size = pagination(current_app.config["PAGE_MAX"])
    total = db.session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    rows = db.session.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).all()
    return jsonify(
        data={key: [serialize(r) for r in rows]},
        metadata={
            "page": page,
            "page_size": page_size,
            "pages": math.ceil(total / page_size),
            "total_objects": total,
        },
    )
