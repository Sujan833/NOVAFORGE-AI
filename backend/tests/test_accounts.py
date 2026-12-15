"""Sign-in (Firebase), per-user projects, limits, profile and Copilot undo. Token checks are faked."""
import pytest

import accounts
from config import Config
from conftest import GOOD_HTML, FakeEngine

USERS = {
    "tok-alice": {"uid": "alice", "email": "alice@example.com", "name": "Alice", "picture": "",
                  "emailVerified": True, "provider": "google.com"},
    "tok-bob": {"uid": "bob", "email": "bob@example.com", "name": "Bob", "picture": "",
                "emailVerified": True, "provider": "password"},
    "tok-new": {"uid": "new", "email": "new@example.com", "name": "", "picture": "",
                "emailVerified": False, "provider": "password"},
}


@pytest.fixture
def client(store, monkeypatch):
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "novaforge-test")
    monkeypatch.setattr(Config, "FIREBASE_API_KEY", "AIzaTestKeyForFirebase1234567")
    monkeypatch.setattr(Config, "ADMIN_EMAILS", [])
    monkeypatch.setattr(Config, "DAILY_BUILD_LIMIT", 2)

    def fake_verify(token):
        if token not in USERS:
            raise accounts.AuthError("Please sign in to use NovaForge.")
        return dict(USERS[token])
    monkeypatch.setattr(accounts, "verify_token", fake_verify)
    from app import create_app
    app = create_app(engine=FakeEngine([], configured=False), store=store)
    return app.test_client()


def h(tok):
    return {"Authorization": f"Bearer {tok}"}


def build(client, tok, name):
    return client.post("/api/generate", headers=h(tok),
                       json={"projectName": name, "description": "A small bakery website with a menu", "mode": "studio"})


def test_public_endpoints_and_login_required(client):
    assert client.get("/api/health").status_code == 200
    cfg = client.get("/api/auth/config").get_json()
    assert cfg["enabled"] and cfg["config"]["projectId"] == "novaforge-test"
    r = client.get("/api/projects")
    assert r.status_code == 401 and r.get_json()["authRequired"]


def test_first_user_is_admin_and_profile(client):
    me = client.get("/api/me", headers=h("tok-alice")).get_json()
    assert me["user"]["role"] == "admin" and me["user"]["email"] == "alice@example.com"
    me2 = client.get("/api/me", headers=h("tok-bob")).get_json()
    assert me2["user"]["role"] == "user" and me2["stats"]["buildLimit"] == 2
    upd = client.put("/api/me", headers=h("tok-bob"), json={"name": "Bobby"}).get_json()
    assert upd["user"]["name"] == "Bobby"


def test_projects_are_private_and_names_never_collide(client):
    client.get("/api/me", headers=h("tok-alice"))  # alice = admin
    assert build(client, "tok-bob", "Bakery").get_json()["success"]
    r = build(client, "tok-new", "Bakery")
    assert r.status_code == 403 and r.get_json()["needsVerification"]  # unverified email
    USERS["tok-carol"] = dict(USERS["tok-bob"], uid="carol", email="carol@example.com")
    res = build(client, "tok-carol", "Bakery").get_json()
    assert res["projectName"] == "Bakery-2"
    bob = client.get("/api/projects", headers=h("tok-bob")).get_json()["projects"]
    carol = client.get("/api/projects", headers=h("tok-carol")).get_json()["projects"]
    assert bob == ["Bakery"] and carol == ["Bakery-2"]
    assert client.get("/api/projects/Bakery", headers=h("tok-carol")).status_code == 404
    assert client.get("/api/projects/Bakery", headers=h("tok-bob")).status_code == 200
    admin = client.get("/api/projects", headers=h("tok-alice")).get_json()["projects"]
    assert set(admin) == {"Bakery", "Bakery-2"}


def test_daily_build_limit(client):
    client.get("/api/me", headers=h("tok-alice"))
    assert build(client, "tok-bob", "One").status_code == 200
    assert build(client, "tok-bob", "Two").status_code == 200
    r = build(client, "tok-bob", "Three")
    assert r.status_code == 429 and "today" in r.get_json()["error"]


def test_only_admin_changes_ai_keys(client):
    client.get("/api/me", headers=h("tok-alice"))
    r = client.post("/api/settings/ai", headers=h("tok-bob"), json={"apiKey": "AIzaSomething"})
    assert r.status_code == 403


def test_copilot_undo_restores_previous_version(store):
    from app import create_app
    import json as _json
    engine = FakeEngine([GOOD_HTML], configured=True)
    c = create_app(engine=engine, store=store).test_client()
    c.post("/api/generate", json={"projectName": "Undo-Test", "description": "jewelry shop", "features": ["Database"]})
    before = c.get("/api/projects/Undo-Test").get_json()["code"]["html"]
    c.application.extensions["novaforge"]["engine"].engine.responses = [_json.dumps({"summary": "Added note", "edits": [
        {"find": "</main>", "replace": "<p>Free shipping today</p></main>"}]})]
    assert c.post("/api/copilot-modify", json={"projectName": "Undo-Test", "instruction": "add a note"}).get_json()["success"]
    hist = c.get("/api/projects/Undo-Test/history").get_json()["versions"]
    assert len(hist) == 1 and hist[0]["label"] == "add a note"
    u = c.post("/api/projects/Undo-Test/undo").get_json()
    assert u["success"] and "Free shipping" not in u["code"]["html"] and u["code"]["html"] == before
    assert c.post("/api/projects/Undo-Test/undo").status_code == 404


def test_proxied_requests_are_never_local(store):
    from app import create_app
    c = create_app(engine=FakeEngine([], configured=False), store=store).test_client()
    assert c.get("/api/auth/config").get_json()["canSetup"] is True
    via_proxy = c.get("/api/auth/config", headers={"X-Forwarded-For": "203.0.113.9"}).get_json()
    assert via_proxy["canSetup"] is False
    r = c.post("/api/settings/ai", headers={"X-Forwarded-For": "203.0.113.9"}, json={"apiKey": "AIzaX"})
    assert r.status_code == 403


def test_public_server_without_sign_in_is_locked(store, monkeypatch):
    monkeypatch.setattr(Config, "BEHIND_PROXY", True)
    from app import create_app
    c = create_app(engine=FakeEngine([], configured=False), store=store).test_client()
    assert c.get("/api/health").status_code == 200
    r = c.get("/api/projects")
    assert r.status_code == 503 and "FIREBASE" in r.get_json()["error"]
