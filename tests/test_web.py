import re

from conftest import add_customer, set_days_quiet
from models import Customer, db


def token(client):
    """Put a CSRF token in the session and return it (what a real page does)."""
    with client.session_transaction() as s:
        s["_csrf"] = "test-token"
    return "test-token"


def post(client, url, data=None, **kwargs):
    data = dict(data or {})
    data["csrf_token"] = token(client)
    return client.post(url, data=data, **kwargs)


def web_register(client, username="monica", email="monica@example.com", password="strongpass1"):
    return post(client, "/register", {"username": username, "email": email, "password": password})


# ----------------------------------------------------------------- pages
def test_root_redirects_to_login(client):
    res = client.get("/")
    assert res.status_code == 302 and "/login" in res.headers["Location"]


def test_login_and_register_pages_render(client):
    assert b"Log in to SmartOps" in client.get("/login").data
    assert b"Create your account" in client.get("/register").data


def test_dashboard_requires_login(client):
    res = client.get("/dashboard")
    assert res.status_code == 302 and "/login" in res.headers["Location"]


def test_register_through_the_form(client):
    res = web_register(client)
    assert res.status_code == 302 and "/dashboard" in res.headers["Location"]
    page = client.get("/dashboard")
    assert b"Add your first customer" in page.data


def test_register_form_shows_errors(client):
    res = post(client, "/register", {"username": "x", "email": "bad", "password": "1"})
    assert res.status_code == 200
    assert b"Enter a valid email address." in res.data
    assert b"At least 8 characters." in res.data or b"Password must be at least 8 characters." in res.data


def test_login_logout_flow(client, app):
    web_register(client)
    post(client, "/logout")
    assert client.get("/dashboard").status_code == 302
    bad = post(client, "/login", {"username": "monica", "password": "wrong-pass"})
    assert b"Incorrect username or password." in bad.data
    good = post(client, "/login", {"username": "monica", "password": "strongpass1"})
    assert good.status_code == 302
    assert client.get("/dashboard").status_code == 200


def test_login_does_not_redirect_to_other_sites(client):
    web_register(client)
    post(client, "/logout")
    for evil in ("https://evil.example", "//evil.example", "http://evil.example/x"):
        res = post(client, f"/login?next={evil}", {"username": "monica", "password": "strongpass1"})
        assert res.status_code == 302
        assert "evil.example" not in res.headers["Location"], evil
        post(client, "/logout")


# ------------------------------------------------------------------ CSRF
def test_forms_without_csrf_token_are_rejected(client):
    res = client.post("/register", data={"username": "monica", "email": "m@example.com", "password": "strongpass1"})
    assert res.status_code == 400
    with client.session_transaction() as s:
        s["_csrf"] = "right"
    res = client.post("/register", data={"csrf_token": "wrong", "username": "monica",
                                          "email": "m@example.com", "password": "strongpass1"})
    assert res.status_code == 400


# ------------------------------------------------------------- customers
def test_add_customer_and_see_on_dashboard(client):
    web_register(client)
    res = post(client, "/customers/new", {
        "name": "Emeka Okafor", "phone": "0803 111 2222", "request": "Wedding cake",
        "email": "", "last_contacted": "2026-01-01"})
    assert res.status_code == 302
    dash = client.get("/dashboard").data
    assert b"Emeka Okafor" in dash and b"Gone quiet" in dash and b"Write message" in dash


def test_add_customer_form_errors(client):
    web_register(client)
    res = post(client, "/customers/new", {"name": "", "phone": "abc"})
    assert res.status_code == 200
    assert b"Customer name is required." in res.data


def test_customers_list_search_and_filter(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka", "last_contacted": "2026-01-01"})
    post(client, "/customers/new", {"name": "Amaka"})
    assert b"Emeka" in client.get("/customers?risk=HIGH").data
    assert b"Amaka" not in client.get("/customers?risk=HIGH").data
    assert b"Amaka" in client.get("/customers?q=ama").data
    assert b"No customers match" in client.get("/customers?q=zzz").data


def test_customer_detail_edit_delete(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka", "phone": "0803 111 2222"})
    with app.app_context():
        cid = Customer.query.first().id
    assert b"Emeka" in client.get(f"/customers/{cid}").data
    res = post(client, f"/customers/{cid}/edit", {"name": "Emeka Okafor", "phone": "0803 111 2222"})
    assert res.status_code == 302
    assert b"Emeka Okafor" in client.get(f"/customers/{cid}").data
    assert b'value="Emeka Okafor"' in client.get(f"/customers/{cid}/edit").data
    post(client, f"/customers/{cid}/delete")
    assert client.get(f"/customers/{cid}").status_code == 404


def test_customer_names_are_escaped(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "<script>alert(1)</script>"})
    with app.app_context():
        cid = Customer.query.first().id
    page = client.get(f"/customers/{cid}").data
    assert b"<script>alert(1)</script>" not in page
    assert b"&lt;script&gt;" in page


def test_other_users_customers_are_404(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka"})
    with app.app_context():
        cid = Customer.query.first().id
    other = app.test_client()
    web_register(other, "bola", "bola@example.com")
    assert other.get(f"/customers/{cid}").status_code == 404
    assert post(other, f"/customers/{cid}/delete").status_code == 404
    assert post(other, f"/customers/{cid}/suggest").status_code == 404


# ----------------------------------------------------- suggest & follow-ups
def test_write_message_shows_suggestion(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka Okafor", "phone": "0803 111 2222",
                                    "request": "wedding cake", "last_contacted": "2026-01-01"})
    with app.app_context():
        cid = Customer.query.first().id
    page = post(client, f"/customers/{cid}/suggest").data
    assert b"Hello Emeka" in page
    assert b"wa.me/2348031112222" in page  # Nigerian number converted for WhatsApp
    assert b"Copy message" in page


def test_log_followup_through_the_form_resets_clock(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka", "last_contacted": "2026-01-01"})
    with app.app_context():
        cid = Customer.query.first().id
    res = post(client, f"/customers/{cid}/followups", {
        "follow_up_type": "whatsapp", "status": "Completed", "notes": "Sent a message", "ai_suggested": "1"})
    assert res.status_code == 302
    page = client.get(f"/customers/{cid}").data
    assert b"Contacted today" in page and b"Active" in page
    assert b"Sent a message" in page and b"AI-assisted" in page


def test_log_followup_validation_error(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka"})
    with app.app_context():
        cid = Customer.query.first().id
    res = post(client, f"/customers/{cid}/followups", {"follow_up_type": "pigeon", "status": "Completed"})
    assert res.status_code == 400
    assert b"Choose one of" in res.data


def test_mark_pending_followup_completed(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka", "last_contacted": "2026-01-01"})
    with app.app_context():
        cid = Customer.query.first().id
    post(client, f"/customers/{cid}/followups", {"follow_up_type": "call", "status": "Pending"})
    assert b"Mark completed" in client.get(f"/customers/{cid}").data
    from models import FollowUp
    with app.app_context():
        fid = FollowUp.query.first().id
    post(client, f"/followups/{fid}/complete")
    page = client.get(f"/customers/{cid}").data
    assert b"Mark completed" not in page and b"Contacted today" in page


def test_error_page_for_missing_customer(client):
    web_register(client)
    res = client.get("/customers/9999")
    assert res.status_code == 404 and b"Page not found" in res.data


def test_security_headers_present(client):
    res = client.get("/login")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"


# ------------------------------------------------------- tone and briefing
def test_tone_selector_and_pidgin_rewrite(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka Okafor", "request": "wedding cake",
                                    "last_contacted": "2026-01-01"})
    with app.app_context():
        cid = Customer.query.first().id
    page = client.get(f"/customers/{cid}").data
    assert b'name="tone"' in page and b"Pidgin" in page
    pidgin = post(client, f"/customers/{cid}/suggest", {"tone": "pidgin"}).data
    assert b"how you dey" in pidgin and b"Rewrite" in pidgin


def test_dashboard_briefing(client, app):
    web_register(client)
    post(client, "/customers/new", {"name": "Emeka Okafor", "request": "wedding cake",
                                    "last_contacted": "2026-01-01"})
    dash = client.get("/dashboard").data
    assert b"Get today&#39;s briefing" in dash or b"Get today's briefing" in dash
    page = post(client, "/dashboard/briefing").data
    assert b"Start with Emeka" in page
    assert b"Ready-made summary" in page  # honest label when no AI key is set


def test_briefing_requires_login(client):
    res = client.post("/dashboard/briefing", data={"csrf_token": "x"})
    assert res.status_code in (302, 400)
