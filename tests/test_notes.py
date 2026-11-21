def test_member_crud_in_own_team(api, teams, note):
    lucas = api.as_("lucas")
    assert note["version"] == 1 and note["created_by"] is not None
    assert lucas.get(f"/notes/{note['id']}").get_json()["data"]["note"]["content"] == "<h1>hi</h1>"
    r = lucas.patch(f"/notes/{note['id']}", json={"title": "Runbook v2", "version": 1})
    assert r.status_code == 200 and r.get_json()["data"]["note"]["version"] == 2
    assert lucas.delete(f"/notes/{note['id']}").status_code == 204
    assert lucas.get(f"/notes/{note['id']}").status_code == 404


def test_teammate_can_edit_note_they_did_not_create(api, note):
    r = api.as_("octavio").patch(f"/notes/{note['id']}", json={"content": "edited", "version": 1})
    assert r.status_code == 200 and r.get_json()["data"]["note"]["updated_by"] != note["created_by"]


def test_outsider_cannot_see_or_touch_note(api, note):
    eve = api.as_("eve")
    assert eve.get(f"/notes/{note['id']}").status_code == 404
    assert eve.patch(f"/notes/{note['id']}", json={"title": "x", "version": 1}).status_code == 404
    assert eve.delete(f"/notes/{note['id']}").status_code == 404
    assert eve.get("/notes").get_json()["metadata"]["total_objects"] == 0


def test_member_cannot_create_note_in_foreign_team(api, teams):
    r = api.as_("lucas").post("/notes", json={"team_id": teams["secret"], "title": "sneaky"})
    assert r.status_code == 403


def test_member_cannot_move_note_to_foreign_team(api, teams, note):
    r = api.as_("lucas").patch(f"/notes/{note['id']}", json={"team_id": teams["secret"], "version": 1})
    assert r.status_code == 403


def test_member_can_move_note_between_own_teams(api, teams):
    octavio = api.as_("octavio")
    n = octavio.post("/notes", json={"team_id": teams["platform"], "title": "t"}).get_json()["data"]["note"]
    r = octavio.patch(f"/notes/{n['id']}", json={"team_id": teams["analytics"], "version": 1})
    assert r.status_code == 200 and r.get_json()["data"]["note"]["team_id"] == teams["analytics"]


def test_viewer_is_read_only(api, note, teams):
    vera = api.as_("vera")
    assert vera.get(f"/notes/{note['id']}").status_code == 200
    assert vera.patch(f"/notes/{note['id']}", json={"title": "x", "version": 1}).status_code == 403
    assert vera.delete(f"/notes/{note['id']}").status_code == 403
    assert vera.post("/notes", json={"team_id": teams["platform"], "title": "x"}).status_code == 403


def test_admin_manages_any_note(api, teams, note):
    admin = api.as_("admin")
    assert admin.get(f"/notes/{note['id']}").status_code == 200
    r = admin.post("/notes", json={"team_id": teams["secret"], "title": "admin note"})
    assert r.status_code == 201
    assert admin.post("/notes", json={"team_id": 9999, "title": "x"}).status_code == 422


def test_list_filters_and_pagination(api, teams):
    octavio = api.as_("octavio")
    for i in range(3):
        octavio.post("/notes", json={"team_id": teams["platform"], "title": f"plat {i}"})
    octavio.post("/notes", json={"team_id": teams["analytics"], "title": "quarterly report"})
    assert octavio.get("/notes").get_json()["metadata"]["total_objects"] == 4
    assert octavio.get(f"/notes?team_id={teams['analytics']}").get_json()["metadata"]["total_objects"] == 1
    assert octavio.get("/notes?q=QUARTER").get_json()["metadata"]["total_objects"] == 1
    r = octavio.get("/notes?page=2&page_size=3").get_json()
    assert len(r["data"]["notes"]) == 1
    assert r["metadata"] == {"page": 2, "page_size": 3, "pages": 2, "total_objects": 4}
    # past the last page: empty list, not an error
    assert octavio.get("/notes?page=9&page_size=3").get_json()["data"]["notes"] == []
    r = octavio.get("/notes?page=0&page_size=500")
    assert r.status_code == 422 and set(r.get_json()["error"]["details"]) == {"page", "page_size"}
    assert octavio.get("/notes?page=abc").status_code == 422
    # lucas is not in Analytics: the filter can't widen his scope
    assert api.as_("lucas").get(f"/notes?team_id={teams['analytics']}").get_json()["metadata"]["total_objects"] == 0


def test_stale_version_is_rejected_not_overwritten(api, note):
    """Two people load v1; the second save must not silently erase the first."""
    lucas, octavio = api.as_("lucas"), api.as_("octavio")
    assert lucas.patch(f"/notes/{note['id']}", json={"content": "lucas edit", "version": 1}).status_code == 200
    r = octavio.patch(f"/notes/{note['id']}", json={"content": "octavio edit", "version": 1})
    assert r.status_code == 409
    assert r.get_json()["error"]["details"]["current_version"] == 2
    assert lucas.get(f"/notes/{note['id']}").get_json()["data"]["note"]["content"] == "lucas edit"


def test_update_requires_version(api, note):
    r = api.as_("lucas").patch(f"/notes/{note['id']}", json={"title": "x"})
    assert r.status_code == 422 and "version" in r.get_json()["error"]["details"]


def test_put_replaces_content(api, note):
    r = api.as_("lucas").put(f"/notes/{note['id']}", json={"title": "T", "version": 1})
    assert r.status_code == 200 and r.get_json()["data"]["note"]["content"] == ""


def test_db_level_race_is_caught(app, api, note):
    """Simulate a writer committing between our read and our write: the
    version-guarded UPDATE matches 0 rows and the API returns 409."""
    from app.extensions import db
    from app.models import Note

    original_commit = db.session.commit

    def racing_commit():
        db.session.commit = original_commit
        # concurrent writer bumps the row behind the ORM's back
        db.session.execute(db.update(Note.__table__).where(Note.__table__.c.id == note["id"])
                           .values(version=Note.__table__.c.version + 1))
        return original_commit()

    with app.app_context():
        db.session.commit = racing_commit
        r = api.as_("lucas").patch(f"/notes/{note['id']}", json={"title": "mine", "version": 1})
        db.session.commit = original_commit
    assert r.status_code == 409
