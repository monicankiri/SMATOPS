from conftest import add_customer, register, set_days_quiet


# ------------------------------------------------------------------ auth
def test_register_logs_in_and_returns_user(client):
    res = register(client)
    assert res.status_code == 201
    assert res.get_json()["user"]["username"] == "monica"
    assert "password" not in res.get_json()["user"]
    assert client.get("/api/customers").status_code == 200


def test_register_duplicate_is_conflict(client):
    register(client)
    res = register(client, username="MONICA", email="other@example.com")
    assert res.status_code == 409
    assert "username" in res.get_json()["fields"]


def test_register_validation_errors(client):
    res = client.post("/api/auth/register", json={"username": "x", "email": "bad", "password": "1"})
    assert res.status_code == 400
    assert set(res.get_json()["fields"]) == {"username", "email", "password"}


def test_login_with_username_or_email(client):
    register(client)
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"username": "monica", "password": "strongpass1"}).status_code == 200
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "monica@example.com", "password": "strongpass1"}).status_code == 200


def test_login_wrong_password(client):
    register(client)
    client.post("/api/auth/logout")
    res = client.post("/api/auth/login", json={"username": "monica", "password": "nope-nope"})
    assert res.status_code == 401


def test_logout_ends_session(auth):
    assert auth.post("/api/auth/logout").status_code == 200
    assert auth.get("/api/customers").status_code == 401


def test_protected_routes_require_login(client):
    for method, url in [("get", "/api/customers"), ("get", "/api/followups/due"),
                        ("get", "/api/dashboard/summary"), ("get", "/api/customers/1")]:
        res = getattr(client, method)(url)
        assert res.status_code == 401, url
        assert res.get_json()["error"]


def test_post_must_be_json(client):
    res = client.post("/api/auth/login", data="username=a&password=b",
                      content_type="application/x-www-form-urlencoded")
    assert res.status_code == 415


def test_non_object_json_is_rejected(client):
    res = client.post("/api/auth/login", json=["not", "an", "object"])
    assert res.status_code == 400


# ------------------------------------------------------------- customers
def test_create_and_get_customer(auth):
    cid = add_customer(auth, "Emeka Okafor", days=28)
    res = auth.get(f"/api/customers/{cid}")
    body = res.get_json()["customer"]
    assert body["name"] == "Emeka Okafor"
    assert body["days_inactive"] == 28
    assert body["risk_level"] == "HIGH"
    assert body["followups"] == []


def test_new_customer_without_date_starts_healthy(auth):
    cid = add_customer(auth)
    assert auth.get(f"/api/customers/{cid}").get_json()["customer"]["risk_level"] == "HEALTHY"


def test_create_customer_with_past_last_contacted(auth):
    res = auth.post("/api/customers", json={"name": "Old Friend", "last_contacted": "2020-01-01"})
    assert res.status_code == 201
    assert res.get_json()["customer"]["risk_level"] == "HIGH"


def test_create_customer_validation(auth):
    res = auth.post("/api/customers", json={"phone": "abc"})
    assert res.status_code == 400
    assert set(res.get_json()["fields"]) == {"name", "phone"}


def test_list_customers_sorted_most_urgent_first(auth):
    add_customer(auth, "Healthy", days=1)
    add_customer(auth, "Medium", days=9)
    add_customer(auth, "High old", days=30)
    add_customer(auth, "High new", days=15)
    names = [c["name"] for c in auth.get("/api/customers").get_json()["customers"]]
    assert names == ["High old", "High new", "Medium", "Healthy"]


def test_filter_by_risk_and_search(auth):
    add_customer(auth, "Emeka", days=20, request="cake")
    add_customer(auth, "Amaka", days=2, request="braids")
    high = auth.get("/api/customers?risk=high").get_json()
    assert [c["name"] for c in high["customers"]] == ["Emeka"]
    found = auth.get("/api/customers?q=braid").get_json()
    assert [c["name"] for c in found["customers"]] == ["Amaka"]
    assert auth.get("/api/customers?risk=extreme").status_code == 400


def test_update_customer_partial(auth):
    cid = add_customer(auth, "Emeka")
    res = auth.put(f"/api/customers/{cid}", json={"phone": "0809 000 1111"})
    assert res.status_code == 200
    body = res.get_json()["customer"]
    assert body["phone"] == "0809 000 1111"
    assert body["name"] == "Emeka"


def test_update_customer_validation(auth):
    cid = add_customer(auth)
    assert auth.put(f"/api/customers/{cid}", json={"name": ""}).status_code == 400


def test_delete_customer_removes_followups_too(auth):
    cid = add_customer(auth)
    auth.post("/api/followups", json={"customer_id": cid, "follow_up_type": "call", "status": "Completed"})
    assert auth.delete(f"/api/customers/{cid}").status_code == 200
    assert auth.get(f"/api/customers/{cid}").status_code == 404
    assert auth.get("/api/followups").get_json()["count"] == 0


def test_customers_are_private_to_their_owner(auth, other_client):
    cid = add_customer(auth, "Emeka")
    assert other_client.get(f"/api/customers/{cid}").status_code == 404
    assert other_client.put(f"/api/customers/{cid}", json={"name": "Hacked"}).status_code == 404
    assert other_client.delete(f"/api/customers/{cid}").status_code == 404
    assert other_client.post(f"/api/customers/{cid}/suggest").status_code == 404
    assert other_client.get("/api/customers").get_json()["count"] == 0
    assert auth.get(f"/api/customers/{cid}").get_json()["customer"]["name"] == "Emeka"


# ------------------------------------------------------------ follow-ups
def test_completed_followup_resets_the_clock(auth):
    cid = add_customer(auth, days=28)
    res = auth.post("/api/followups", json={
        "customer_id": cid, "follow_up_type": "whatsapp", "status": "Completed", "notes": "Sent message"})
    assert res.status_code == 201
    assert res.get_json()["customer"]["risk_level"] == "HEALTHY"
    assert res.get_json()["customer"]["days_inactive"] == 0


def test_no_response_also_resets_the_clock(auth):
    cid = add_customer(auth, days=20)
    res = auth.post("/api/followups", json={"customer_id": cid, "follow_up_type": "call", "status": "No Response"})
    assert res.get_json()["customer"]["risk_level"] == "HEALTHY"


def test_pending_followup_does_not_reset_the_clock(auth):
    cid = add_customer(auth, days=20)
    res = auth.post("/api/followups", json={"customer_id": cid, "follow_up_type": "sms", "status": "Pending"})
    assert res.status_code == 201
    assert res.get_json()["customer"]["risk_level"] == "HIGH"


def test_followup_requires_own_customer(auth, other_client):
    cid = add_customer(auth)
    res = other_client.post("/api/followups", json={"customer_id": cid, "follow_up_type": "call"})
    assert res.status_code == 404


def test_followup_bad_customer_id_types(auth):
    for bad in (None, "1", [1], True, 999):
        res = auth.post("/api/followups", json={"customer_id": bad, "follow_up_type": "call"})
        assert res.status_code == 404, bad


def test_followup_validation(auth):
    cid = add_customer(auth)
    res = auth.post("/api/followups", json={"customer_id": cid, "follow_up_type": "pigeon"})
    assert res.status_code == 400


def test_followup_records_ai_flag(auth):
    cid = add_customer(auth)
    res = auth.post("/api/followups", json={
        "customer_id": cid, "follow_up_type": "whatsapp", "ai_suggested": True})
    assert res.get_json()["followup"]["ai_suggested"] is True


def test_update_followup_status_resets_clock(auth):
    cid = add_customer(auth, days=20)
    fid = auth.post("/api/followups", json={
        "customer_id": cid, "follow_up_type": "call", "status": "Pending"}).get_json()["followup"]["id"]
    res = auth.put(f"/api/followups/{fid}", json={"status": "Completed", "notes": "Spoke to him"})
    assert res.status_code == 200
    assert res.get_json()["followup"]["status"] == "Completed"
    assert auth.get(f"/api/customers/{cid}").get_json()["customer"]["risk_level"] == "HEALTHY"


def test_update_followup_validation_and_ownership(auth, other_client):
    cid = add_customer(auth)
    fid = auth.post("/api/followups", json={"customer_id": cid, "follow_up_type": "call"}).get_json()["followup"]["id"]
    assert auth.put(f"/api/followups/{fid}", json={}).status_code == 400
    assert auth.put(f"/api/followups/{fid}", json={"status": "Maybe"}).status_code == 400
    assert other_client.put(f"/api/followups/{fid}", json={"status": "Completed"}).status_code == 404


def test_list_followups_filters(auth):
    c1 = add_customer(auth, "One")
    c2 = add_customer(auth, "Two")
    auth.post("/api/followups", json={"customer_id": c1, "follow_up_type": "call", "status": "Completed"})
    auth.post("/api/followups", json={"customer_id": c2, "follow_up_type": "sms", "status": "Pending"})
    assert auth.get("/api/followups").get_json()["count"] == 2
    assert auth.get(f"/api/followups?customer_id={c1}").get_json()["count"] == 1
    assert auth.get("/api/followups?status=Pending").get_json()["count"] == 1


def test_due_lists_high_and_medium_only(auth):
    add_customer(auth, "Healthy", days=2)
    add_customer(auth, "Medium", days=8)
    add_customer(auth, "High", days=40)
    body = auth.get("/api/followups/due").get_json()
    assert [c["name"] for c in body["customers"]] == ["High", "Medium"]
    assert body["count"] == 2


# ------------------------------------------------------------- dashboard
def test_dashboard_summary_counts(auth):
    add_customer(auth, "A", days=30)
    add_customer(auth, "B", days=14)
    add_customer(auth, "C", days=9)
    add_customer(auth, "D", days=1)
    cid = add_customer(auth, "E", days=0)
    auth.post("/api/followups", json={"customer_id": cid, "follow_up_type": "call", "status": "Pending"})
    body = auth.get("/api/dashboard/summary").get_json()
    assert body == {"total_customers": 5, "high": 2, "medium": 1, "healthy": 2, "pending_followups": 1}


def test_dashboard_summary_is_per_user(auth, other_client):
    add_customer(auth, "A", days=30)
    assert other_client.get("/api/dashboard/summary").get_json()["total_customers"] == 0


# ----------------------------------------------------------- ai endpoint
def test_suggest_returns_template_without_api_key(auth):
    cid = add_customer(auth, "Emeka Okafor", days=28, request="wedding cake")
    body = auth.post(f"/api/customers/{cid}/suggest").get_json()
    assert body["source"] == "template"
    assert "Emeka" in body["message"] and "wedding cake" in body["message"]
    assert body["risk_level"] == "HIGH" and body["days_inactive"] == 28


def test_404_for_unknown_api_route_is_json(auth):
    res = auth.get("/api/nope")
    assert res.status_code == 404
    assert res.get_json()["error"]


def test_suggest_accepts_a_tone(auth):
    cid = add_customer(auth, "Emeka Okafor", days=28, request="wedding cake")
    body = auth.post(f"/api/customers/{cid}/suggest", json={"tone": "pidgin"}).get_json()
    assert body["tone"] == "pidgin" and "how you dey" in body["message"]
    body = auth.post(f"/api/customers/{cid}/suggest", json={"tone": "nonsense"}).get_json()
    assert body["tone"] == "friendly"
