"""The shipped demo data must demonstrate scoping correctly: each user sees
exactly their own teams' notes, and the viewer can read but not write."""
import pytest

from app import create_app
from app.config import TestConfig
from app.demo import DEMO_PASSWORD, NOTES
from app.extensions import db
from app.seed import demo_data, ensure_user, sync_roles


@pytest.fixture
def demo():
    app = create_app(TestConfig)
    with app.app_context():
        db.create_all()
        sync_roles()
        ensure_user("Admin", "admin@example.com", "admin12345", "admin")
        demo_data()
        demo_data()  # idempotent: running init-db twice must not duplicate anything
        db.session.commit()
        c = app.test_client()

        def login(email, pw=DEMO_PASSWORD):
            r = c.post("/auth/login", json={"email": email, "password": pw})
            assert r.status_code == 200, r.get_json()
            return {"Authorization": f"Bearer {r.get_json()['data']['access_token']}"}

        yield c, login
        db.session.remove()
        db.drop_all()


def _titles_by_team(teams):
    return {title for team, _, title, _ in NOTES if team in teams}


@pytest.mark.parametrize("email,teams", [
    ("lucas@example.com", {"Platform"}),
    ("octavio@example.com", {"Platform", "Analytics"}),
    ("maya@example.com", {"Analytics"}),
    ("sam@example.com", {"Design"}),
    ("vera@example.com", {"Analytics"}),
])
def test_each_demo_user_sees_exactly_their_teams_notes(demo, email, teams):
    c, login = demo
    items = c.get("/notes?page_size=100", headers=login(email)).get_json()["data"]["notes"]
    assert {n["title"] for n in items} == _titles_by_team(teams)


def test_admin_sees_every_note_once(demo):
    c, login = demo
    body = c.get("/notes?page_size=100", headers=login("admin@example.com", "admin12345")).get_json()
    assert body["metadata"]["total_objects"] == len(NOTES)


def test_viewer_can_read_but_not_edit(demo):
    c, login = demo
    h = login("vera@example.com")
    note = c.get("/notes", headers=h).get_json()["data"]["notes"][0]
    assert c.get(f"/notes/{note['id']}", headers=h).status_code == 200
    r = c.patch(f"/notes/{note['id']}", headers=h, json={"title": "x", "version": note["version"]})
    assert r.status_code == 403


def test_member_cannot_open_other_teams_note(demo):
    c, login = demo
    design = c.get("/notes", headers=login("sam@example.com")).get_json()["data"]["notes"][0]
    assert c.get(f"/notes/{design['id']}", headers=login("lucas@example.com")).status_code == 404
