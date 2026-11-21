from flask import Blueprint, g, request

from ..authz import require
from ..errors import APIError
from ..extensions import db
from ..models import AuditLog
from .common import paginate

bp = Blueprint("audit", __name__, url_prefix="/audit")


@bp.get("")
def list_audit():
    scope = require(g.user, "audit", "read")
    if scope != "global":  # only a global audit grant is meaningful today
        raise APIError(403, "forbidden", "Audit log requires a global grant.")
    where = []
    for param, col in (("actor_id", AuditLog.actor_id), ("resource_id", AuditLog.resource_id)):
        if (v := request.args.get(param)) is not None:
            if not v.isdigit():
                raise APIError(422, "validation_error", f"Query parameter '{param}' must be an integer.")
            where.append(col == int(v))
    if rt := request.args.get("resource_type"):
        where.append(AuditLog.resource_type == rt)
    stmt = db.select(AuditLog).order_by(AuditLog.id.desc())
    for w in where:
        stmt = stmt.where(w)
    return paginate(stmt, "audit_log")
