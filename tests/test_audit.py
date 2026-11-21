def test_actions_are_audited_with_actor(api, ids, note):
    api.as_("lucas").patch(f"/notes/{note['id']}", json={"title": "x", "version": 1})
    api.as_("lucas").patch(f"/users/{ids['lucas']}", json={"password": "another-pass1"})
    log = api.as_("admin").get(f"/audit?actor_id={ids['lucas']}").get_json()["data"]["audit_log"]
    actions = [e["action"] for e in log]
    assert actions == ["user.update", "note.update", "note.create"]  # newest first
    assert "password(redacted)" in log[0]["detail"]["fields"]
    assert "another-pass1" not in str(log)


def test_failed_change_is_not_audited(api, note):
    api.as_("vera").delete(f"/notes/{note['id']}")  # 403
    log = api.as_("admin").get("/audit?resource_type=notes").get_json()["data"]["audit_log"]
    assert [e["action"] for e in log] == ["note.create"]


def test_audit_is_admin_only(api):
    assert api.as_("lucas").get("/audit").status_code == 403


def test_roles_endpoint_describes_policy(api):
    roles = {r["name"]: r for r in api.as_("vera").get("/roles").get_json()["data"]["roles"]}
    assert set(roles) == {"admin", "member", "viewer"}
    assert {"resource": "notes", "action": "read", "scope": "team"} in roles["viewer"]["permissions"]
