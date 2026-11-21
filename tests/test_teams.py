def test_member_lists_only_own_teams(api, teams):
    names = {t["name"] for t in api.as_("octavio").get("/teams").get_json()["data"]["teams"]}
    assert names == {"Platform", "Analytics"}
    assert api.as_("lucas").get(f"/teams/{teams['secret']}").status_code == 404


def test_admin_sees_all_teams(api):
    assert api.as_("admin").get("/teams").get_json()["metadata"]["total_objects"] == 3


def test_member_cannot_create_rename_or_delete_teams(api, teams):
    lucas = api.as_("lucas")
    assert lucas.post("/teams", json={"name": "Mine"}).status_code == 403
    assert lucas.patch(f"/teams/{teams['platform']}", json={"name": "X"}).status_code == 403
    assert lucas.delete(f"/teams/{teams['platform']}").status_code == 403


def test_admin_team_crud_and_unique_name(api):
    admin = api.as_("admin")
    r = admin.post("/teams", json={"name": "Ops"})
    assert r.status_code == 201
    tid = r.get_json()["data"]["team"]["id"]
    assert admin.post("/teams", json={"name": "Ops"}).status_code == 409
    assert admin.put(f"/teams/{tid}", json={"name": "SRE"}).get_json()["data"]["team"]["name"] == "SRE"
    assert admin.delete(f"/teams/{tid}").status_code == 204


def test_team_with_notes_cannot_be_deleted(api, teams, note):
    r = api.as_("admin").delete(f"/teams/{teams['platform']}")
    assert r.status_code == 409


def test_membership_management(api, ids, teams):
    admin, eve = api.as_("admin"), api.as_("eve")
    path = f"/teams/{teams['platform']}/members/{ids['eve']}"
    assert eve.get(f"/teams/{teams['platform']}").status_code == 404
    assert admin.put(path).status_code == 201
    assert admin.put(path).status_code == 200  # idempotent
    assert eve.get(f"/teams/{teams['platform']}").status_code == 200  # access granted at once
    members = {m["id"] for m in eve.get(f"/teams/{teams['platform']}/members").get_json()["data"]["members"]}
    assert ids["eve"] in members and ids["lucas"] in members
    assert admin.delete(path).status_code == 204
    assert eve.get(f"/teams/{teams['platform']}").status_code == 404
    assert admin.delete(path).status_code == 404


def test_member_cannot_add_members(api, ids, teams):
    r = api.as_("lucas").put(f"/teams/{teams['platform']}/members/{ids['eve']}")
    assert r.status_code == 403
