"""Role definitions live in code (reviewed + versioned) and are synced into the DB."""
from .extensions import db
from .models import ACTIONS, Permission, Role, Team, TeamMembership, User

CRUD = {a: "global" for a in ACTIONS}

ROLE_DEFINITIONS = {
    # super user: everything, everywhere
    "admin": {
        "users": dict(CRUD),
        "teams": dict(CRUD),
        "notes": dict(CRUD),
        "audit": {"read": "global"},
    },
    # regular team member: full CRUD on their teams' notes, sees own teams, manages own profile
    "member": {
        "users": {"read": "self", "update": "self"},
        "teams": {"read": "team"},
        "notes": {a: "team" for a in ACTIONS},
    },
    # read-only participant
    "viewer": {
        "users": {"read": "self", "update": "self"},
        "teams": {"read": "team"},
        "notes": {"read": "team"},
    },
}


def sync_roles():
    """Idempotent: make the DB grants match ROLE_DEFINITIONS exactly."""
    for name, grants in ROLE_DEFINITIONS.items():
        role = db.session.scalar(db.select(Role).where(Role.name == name))
        if role is None:
            role = Role(name=name)
            db.session.add(role)
        wanted = {(r, a): s for r, acts in grants.items() for a, s in acts.items()}
        for p in list(role.permissions):
            if (p.resource, p.action) not in wanted:
                role.permissions.remove(p)
        have = {(p.resource, p.action): p for p in role.permissions}
        for (r, a), s in wanted.items():
            if (r, a) in have:
                have[(r, a)].scope = s
            else:
                role.permissions.append(Permission(resource=r, action=a, scope=s))
    db.session.flush()


def get_role(name):
    return db.session.scalar(db.select(Role).where(Role.name == name))


def ensure_user(name, email, password, role_name):
    from .auth import hash_password

    user = db.session.scalar(db.select(User).where(User.email == email.lower()))
    if user is None:
        user = User(name=name, email=email.lower(), password_hash=hash_password(password),
                    role=get_role(role_name))
        db.session.add(user)
        db.session.flush()
    return user


def demo_data():
    """A small, realistic dataset for trying the API by hand."""
    alpha = db.session.scalar(db.select(Team).where(Team.name == "Platform")) or Team(name="Platform")
    beta = db.session.scalar(db.select(Team).where(Team.name == "Analytics")) or Team(name="Analytics")
    db.session.add_all([alpha, beta])
    db.session.flush()
    people = [
        ("Lucas", "lucas@example.com", "member", [alpha]),
        ("Octavio", "octavio@example.com", "member", [alpha, beta]),
        ("Vera", "vera@example.com", "viewer", [beta]),
    ]
    for name, email, role, teams in people:
        u = ensure_user(name, email, "password123", role)
        for t in teams:
            if t.id not in u.team_ids:
                db.session.add(TeamMembership(user_id=u.id, team_id=t.id))
    db.session.flush()
