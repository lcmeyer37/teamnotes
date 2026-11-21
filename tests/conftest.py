import pytest

from app import create_app
from app.config import TestConfig
from app.extensions import db
from app.models import Team, TeamMembership
from app.seed import ensure_user, sync_roles

PASSWORD = "password123"


class Client:
    """Thin wrapper: `api.as_("lucas").get("/notes")`."""

    def __init__(self, flask_client, tokens):
        self._c, self._tokens, self._who = flask_client, tokens, None

    def as_(self, who):
        c = Client(self._c, self._tokens)
        c._who = who
        return c

    def _headers(self):
        return {"Authorization": f"Bearer {self._tokens[self._who]}"} if self._who else {}

    def __getattr__(self, method):
        def call(path, json=None, headers=None, **kw):
            return getattr(self._c, method)(path, json=json, headers={**self._headers(), **(headers or {})}, **kw)
        return call


@pytest.fixture
def app():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        sync_roles()
        platform, analytics, secret = Team(name="Platform"), Team(name="Analytics"), Team(name="Secret")
        db.session.add_all([platform, analytics, secret])
        db.session.flush()
        users = {
            "admin": ensure_user("Admin", "admin@example.com", PASSWORD, "admin"),
            "lucas": ensure_user("Lucas", "lucas@example.com", PASSWORD, "member"),
            "octavio": ensure_user("Octavio", "octavio@example.com", PASSWORD, "member"),
            "vera": ensure_user("Vera", "vera@example.com", PASSWORD, "viewer"),
            "eve": ensure_user("Eve", "eve@example.com", PASSWORD, "member"),
        }
        memberships = [("lucas", platform), ("octavio", platform), ("octavio", analytics),
                       ("vera", platform), ("eve", secret)]
        for who, team in memberships:
            db.session.add(TeamMembership(user_id=users[who].id, team_id=team.id))
        db.session.commit()
        app.ids = {k: u.id for k, u in users.items()}
        app.team_ids = {"platform": platform.id, "analytics": analytics.id, "secret": secret.id}
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def api(app):
    c = app.test_client()
    tokens = {}
    for who in app.ids:
        r = c.post("/auth/login", json={"email": f"{who}@example.com", "password": PASSWORD})
        assert r.status_code == 200, r.get_json()
        tokens[who] = r.get_json()["data"]["access_token"]
    return Client(c, tokens)


@pytest.fixture
def ids(app):
    return app.ids


@pytest.fixture
def teams(app):
    return app.team_ids


@pytest.fixture
def note(api, teams):
    """A note in Platform, created by lucas."""
    r = api.as_("lucas").post("/notes", json={"team_id": teams["platform"], "title": "Runbook",
                                               "content": "<h1>hi</h1>"})
    assert r.status_code == 201, r.get_json()
    return r.get_json()["data"]["note"]
