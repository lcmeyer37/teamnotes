from flask import Blueprint

from ..extensions import db
from ..models import Role
from .common import paginate

bp = Blueprint("roles", __name__, url_prefix="/roles")


@bp.get("")
def list_roles():
    """Any authenticated user may see what each role can do (the policy is not a secret)."""
    return paginate(db.select(Role).order_by(Role.id), "roles")
