from datetime import datetime, timezone

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.models import AllowedEmail, Entry, Habit, Invite, Level, User
from tests.conftest import login

TODAY = datetime.now(timezone.utc).date().isoformat()


def dev_login(client: TestClient, email: str):
    return client.get("/auth/dev", params={"email": email}, follow_redirects=False)


def count(model, **where) -> int:
    with SessionLocal() as db:
        q = select(func.count()).select_from(model)
        for k, v in where.items():
            q = q.where(getattr(model, k) == v)
        return db.scalar(q)


# ---------- Sign-in rules ----------

def test_unlisted_email_cannot_sign_in():
    c = TestClient(app)
    r = dev_login(c, "stranger@example.com")
    assert r.status_code == 303 and r.headers["location"] == "/login?error=not_invited"
    assert c.get("/api/habits").status_code == 401
    assert "isn&#39;t on the list" in c.get("/login?error=not_invited").text
    assert count(User) == 0


def test_admin_can_always_sign_in_and_sees_admin_link(admin):
    page = admin.get("/").text
    assert 'href="/admin"' in page
    assert admin.get("/admin").status_code == 200


def test_admin_adds_email_then_user_can_sign_in(admin):
    assert admin.post("/api/admin/allowed", json={"email": "  New@Example.com "}).status_code == 201
    assert admin.post("/api/admin/allowed", json={"email": "new@example.com"}).status_code == 409
    assert admin.post("/api/admin/allowed", json={"email": "not-an-email"}).status_code == 422
    rows = admin.get("/api/admin/users").json()
    assert any(r["email"] == "new@example.com" and r["status"] == "not signed in yet" for r in rows)
    c = TestClient(app)
    assert dev_login(c, "new@example.com").headers["location"] == "/"
    # Listed email without an account can be taken off the list.
    admin.post("/api/admin/allowed", json={"email": "later@example.com"})
    assert admin.delete("/api/admin/allowed/later@example.com").status_code == 204
    assert dev_login(TestClient(app), "later@example.com").headers["location"].startswith("/login")
    # ...but a registered user must be removed via the user endpoint.
    assert admin.delete("/api/admin/allowed/new@example.com").status_code == 400


def test_non_admin_gets_404(alice):
    assert alice.get("/admin").status_code == 404
    assert 'href="/admin"' not in alice.get("/").text
    for method, url in [("GET", "/api/admin/users"), ("GET", "/api/admin/invites"),
                        ("POST", "/api/admin/invites"), ("POST", "/api/admin/users/1/ban")]:
        assert alice.request(method, url, json={}).status_code == 404, url
    assert TestClient(app).get("/api/admin/users").status_code == 401


# ---------- Invites ----------

def test_invite_flow_is_single_use(admin):
    inv = admin.post("/api/admin/invites", json={"note": "for Anna"}).json()
    assert inv["url"] == f"http://testserver/invite/{inv['code']}"

    anna = TestClient(app)
    page = anna.get(f"/invite/{inv['code']}")
    assert page.status_code == 200 and "You've been invited" in page.text.replace("&#39;", "'")
    assert dev_login(anna, "anna@example.com").headers["location"] == "/"
    assert anna.get("/api/habits").status_code == 200
    assert count(AllowedEmail, email="anna@example.com", source="invite") == 1

    used = next(i for i in admin.get("/api/admin/invites").json() if i["id"] == inv["id"])
    assert used["used_by_email"] == "anna@example.com" and used["used_at"]

    # Second use of the same link fails.
    eve = TestClient(app)
    assert eve.get(f"/invite/{inv['code']}").status_code == 404
    assert dev_login(eve, "eve@example.com").headers["location"].startswith("/login")
    # Revoking a used invite is refused.
    assert admin.delete(f"/api/admin/invites/{inv['id']}").status_code == 400


def test_invite_session_code_cannot_be_reused_after_consumption(admin):
    """Even if two people loaded the page before either signed in, only one gets in."""
    inv = admin.post("/api/admin/invites", json={}).json()
    a, b = TestClient(app), TestClient(app)
    a.get(f"/invite/{inv['code']}")
    b.get(f"/invite/{inv['code']}")
    assert dev_login(a, "a@example.com").headers["location"] == "/"
    assert dev_login(b, "b@example.com").headers["location"].startswith("/login")


def test_revoked_and_unknown_invites(admin):
    inv = admin.post("/api/admin/invites", json={}).json()
    assert admin.delete(f"/api/admin/invites/{inv['id']}").status_code == 204
    assert TestClient(app).get(f"/invite/{inv['code']}").status_code == 404
    assert TestClient(app).get("/invite/nope").status_code == 404


def test_listed_user_does_not_consume_invite(admin, alice):
    inv = admin.post("/api/admin/invites", json={}).json()
    c = TestClient(app)
    c.get(f"/invite/{inv['code']}")
    assert dev_login(c, "alice@example.com").headers["location"] == "/"
    assert count(Invite, used_at=None) == 1


def test_signed_in_user_opening_invite_keeps_it_unused(admin, alice):
    inv = admin.post("/api/admin/invites", json={}).json()
    r = alice.get(f"/invite/{inv['code']}", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert count(Invite, used_at=None) == 1


# ---------- Ban ----------

def test_banned_user_is_read_only(admin, alice):
    level = alice.post("/api/levels", json={"name": "l"}).json()
    habit = alice.post("/api/habits", json={"name": "h"}).json()
    entry = alice.post("/api/entries", json={"habit_id": habit["id"], "date": TODAY}).json()
    uid = next(r["user_id"] for r in admin.get("/api/admin/users").json() if r["email"] == "alice@example.com")

    assert admin.post(f"/api/admin/users/{uid}/ban").json()["banned"] is True
    # Reads still work.
    assert alice.get("/api/habits").status_code == 200
    page = alice.get("/").text
    assert "banned" in page and 'class="readonly"' in page
    # Every write is refused.
    writes = [
        ("POST", "/api/levels", {"name": "x"}), ("PATCH", f"/api/levels/{level['id']}", {"name": "x"}),
        ("DELETE", f"/api/levels/{level['id']}", None),
        ("POST", "/api/habits", {"name": "x"}), ("PATCH", f"/api/habits/{habit['id']}", {"name": "x"}),
        ("DELETE", f"/api/habits/{habit['id']}", None),
        ("POST", "/api/entries", {"habit_id": habit["id"], "date": TODAY}),
        ("POST", f"/api/entries/{entry['id']}/approve", None), ("POST", f"/api/entries/{entry['id']}/miss", None),
        ("POST", f"/api/entries/{entry['id']}/reset", None), ("DELETE", f"/api/entries/{entry['id']}", None),
    ]
    for method, url, body in writes:
        assert alice.request(method, url, json=body).status_code == 403, (method, url)

    assert admin.post(f"/api/admin/users/{uid}/unban").json()["banned"] is False
    assert alice.post("/api/levels", json={"name": "x"}).status_code == 201


# ---------- Remove ----------

def test_remove_deletes_all_user_data(admin, alice, bob):
    level = alice.post("/api/levels", json={"name": "l"}).json()
    habit = alice.post("/api/habits", json={"name": "h", "level_id": level["id"]}).json()
    alice.post("/api/entries", json={"habit_id": habit["id"], "date": TODAY})
    bob_habit = bob.post("/api/habits", json={"name": "b"}).json()
    bob.post("/api/entries", json={"habit_id": bob_habit["id"], "date": TODAY})
    uid = next(r["user_id"] for r in admin.get("/api/admin/users").json() if r["email"] == "alice@example.com")

    assert admin.delete(f"/api/admin/users/{uid}").status_code == 204
    assert count(User, id=uid) == 0
    assert count(Level, user_id=uid) == count(Habit, user_id=uid) == count(Entry, user_id=uid) == 0
    assert count(AllowedEmail, email="alice@example.com") == 0
    # Bob's data is untouched.
    assert count(Habit) == 1 and count(Entry) == 1
    # Alice's old session is dead, and she can't sign back in.
    assert alice.get("/api/habits").status_code == 401
    assert dev_login(TestClient(app), "alice@example.com").headers["location"].startswith("/login")


def test_admin_cannot_be_banned_or_removed(admin):
    uid = next(r["user_id"] for r in admin.get("/api/admin/users").json() if r["email"] == "admin@example.com")
    assert admin.post(f"/api/admin/users/{uid}/ban").status_code == 400
    assert admin.delete(f"/api/admin/users/{uid}").status_code == 400
    assert admin.post("/api/admin/users/9999/ban").status_code == 404


# ---------- Google network failures ----------

def test_google_network_error_shows_retry_message(monkeypatch):
    import httpx
    from app import auth

    async def boom(*a, **kw):
        raise httpx.ConnectTimeout("timed out")

    monkeypatch.setattr(auth.oauth.google, "authorize_access_token", boom)
    monkeypatch.setattr(auth.oauth.google, "authorize_redirect", boom)
    c = TestClient(app)
    for url in ("/auth/google/callback?code=x&state=y", "/auth/google"):
        r = c.get(url, follow_redirects=False)
        assert r.status_code == 303 and r.headers["location"] == "/login?error=google_unreachable", url
    assert "reach Google" in c.get("/login?error=google_unreachable").text
