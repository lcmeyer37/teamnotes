def test_login_ok_returns_token_and_user(api):
    r = api.post("/auth/login", json={"email": "LUCAS@example.com", "password": "password123"})
    assert r.status_code == 200
    body = r.get_json()["data"]
    assert body["token_type"] == "Bearer" and body["access_token"]
    assert body["user"]["email"] == "lucas@example.com"
    assert "password_hash" not in body["user"]


def test_login_wrong_password_and_unknown_email_look_identical(api):
    a = api.post("/auth/login", json={"email": "lucas@example.com", "password": "nope-nope"})
    b = api.post("/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert a.status_code == b.status_code == 401
    assert a.get_json() == b.get_json()


def test_protected_routes_require_token(api):
    assert api.get("/notes").status_code == 401
    r = api.get("/notes", headers={"Authorization": "Bearer garbage"})
    assert r.status_code == 401


def test_health_is_public(api):
    assert api.get("/health").get_json() == {"data": {"status": "ok"}}


def test_me_lists_effective_permissions(api):
    body = api.as_("lucas").get("/auth/me").get_json()["data"]
    perms = {(p["resource"], p["action"]): p["scope"] for p in body["permissions"]}
    assert perms[("notes", "delete")] == "team"
    assert perms[("users", "update")] == "self"
    assert ("users", "create") not in perms


def test_deleted_user_token_stops_working_immediately(api, ids):
    assert api.as_("eve").get("/auth/me").status_code == 200
    assert api.as_("admin").delete(f"/users/{ids['eve']}").status_code == 204
    assert api.as_("eve").get("/auth/me").status_code == 401


def test_malformed_body_is_400_and_validation_is_422(api):
    r = api.post("/auth/login", data="not json", content_type="application/json")
    assert r.status_code == 400
    r = api.post("/auth/login", json={"email": 5})
    assert r.status_code == 422
    assert set(r.get_json()["error"]["details"]) == {"email", "password"}
