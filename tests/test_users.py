def test_admin_full_crud_on_users(api):
    admin = api.as_("admin")
    r = admin.post("/users", json={"name": "New", "email": "new@example.com",
                                   "password": "password123", "role": "viewer"})
    assert r.status_code == 201
    uid = r.get_json()["data"]["user"]["id"]
    assert r.get_json()["data"]["user"]["role"] == "viewer"
    assert admin.get(f"/users/{uid}").status_code == 200
    assert admin.patch(f"/users/{uid}", json={"role": "member"}).get_json()["data"]["user"]["role"] == "member"
    assert admin.delete(f"/users/{uid}").status_code == 204
    assert admin.get(f"/users/{uid}").status_code == 404
    assert admin.get("/users").get_json()["metadata"]["total_objects"] == 5


def test_member_sees_only_self(api, ids):
    body = api.as_("lucas").get("/users").get_json()
    assert [u["id"] for u in body["data"]["users"]] == [ids["lucas"]]
    assert api.as_("lucas").get(f"/users/{ids['octavio']}").status_code == 404  # hidden, not 403


def test_member_can_edit_own_profile(api, ids):
    r = api.as_("lucas").patch(f"/users/{ids['lucas']}", json={"name": "Lucas M"})
    assert r.status_code == 200 and r.get_json()["data"]["user"]["name"] == "Lucas M"


def test_member_can_change_password_and_log_in_with_it(api, ids):
    assert api.as_("lucas").patch(f"/users/{ids['lucas']}",
                                  json={"password": "brand-new-pass"}).status_code == 200
    r = api.post("/auth/login", json={"email": "lucas@example.com", "password": "brand-new-pass"})
    assert r.status_code == 200


def test_member_cannot_promote_self(api, ids):
    r = api.as_("lucas").patch(f"/users/{ids['lucas']}", json={"role": "admin"})
    assert r.status_code == 403
    assert api.as_("lucas").get("/auth/me").get_json()["data"]["user"]["role"] == "member"


def test_member_cannot_create_or_delete_users(api, ids):
    r = api.as_("lucas").post("/users", json={"name": "x", "email": "x@example.com",
                                              "password": "password123"})
    assert r.status_code == 403
    assert api.as_("lucas").delete(f"/users/{ids['lucas']}").status_code == 403


def test_admin_cannot_delete_or_demote_self(api, ids):
    assert api.as_("admin").delete(f"/users/{ids['admin']}").status_code == 409
    assert api.as_("admin").patch(f"/users/{ids['admin']}", json={"role": "member"}).status_code == 409


def test_duplicate_email_conflict_and_validation(api, ids):
    admin = api.as_("admin")
    r = admin.post("/users", json={"name": "Dup", "email": "Lucas@Example.com", "password": "password123"})
    assert r.status_code == 409
    r = admin.post("/users", json={"name": "", "email": "bad", "password": "short", "extra": 1})
    assert r.status_code == 422
    assert set(r.get_json()["error"]["details"]) == {"name", "email", "password", "extra"}
    r = admin.post("/users", json={"name": "R", "email": "r@example.com",
                                   "password": "password123", "role": "god"})
    assert r.status_code == 422


def test_put_requires_full_profile_patch_does_not(api, ids):
    r = api.as_("lucas").put(f"/users/{ids['lucas']}", json={"name": "Only name"})
    assert r.status_code == 422 and "email" in r.get_json()["error"]["details"]
    r = api.as_("lucas").put(f"/users/{ids['lucas']}", json={"name": "L", "email": "l2@example.com"})
    assert r.status_code == 200 and r.get_json()["data"]["user"]["email"] == "l2@example.com"
