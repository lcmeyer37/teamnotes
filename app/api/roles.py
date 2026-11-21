from flask import Blueprint, jsonify

from ..extensions import db
from ..models import Role

bp = Blueprint("roles", __name__, url_prefix="/roles")


@bp.get("")
def list_roles():
    """Any authenticated user may see what each role can do (the policy is not a secret)."""
    roles = db.session.scalars(db.select(Role).order_by(Role.id)).all()
    return jsonify(items=[r.to_dict() for r in roles])
