"""Each user's own database link: validated, tested, stored encrypted, passed to their deployed sites."""
import pytest

import user_db
from config import Config


@pytest.fixture
def client(store):
    from app import create_app
    from conftest import FakeEngine
    return create_app(engine=FakeEngine([], configured=False), store=store).test_client()


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(Config, "SECRET_KEY", "test-secret-key-for-novaforge")


def test_normalize_rejects_bad_and_private_links(monkeypatch):
    monkeypatch.setattr(user_db, "_public_host", lambda h: h != "10.0.0.5")
    with pytest.raises(user_db.UserDbError):
        user_db.normalize("mysql://u:p@db.example.com/x")
    with pytest.raises(user_db.UserDbError):
        user_db.normalize("postgresql://db.example.com/x")          # no user/password
    with pytest.raises(user_db.UserDbError):
        user_db.normalize("postgresql://u:p@db.example.com:22/x")   # odd port
    with pytest.raises(user_db.UserDbError):
        user_db.normalize("postgresql://u:p@10.0.0.5/x")            # private network
    url = user_db.normalize("  psql 'postgresql://u:p@ep-cool-1.neon.tech/neondb?channel_binding=require'  ")
    assert url.startswith("postgresql://u:p@ep-cool-1.neon.tech/neondb?") and "sslmode=require" in url


def test_private_addresses_are_detected():
    assert user_db._public_host("127.0.0.1") is False


def test_encryption_round_trip(key):
    token = user_db.encrypt("postgresql://u:secret@h/db")
    assert "secret" not in token and user_db.decrypt(token) == "postgresql://u:secret@h/db"


def test_my_database_api_and_deploy_env(client, key, monkeypatch):
    import deployer
    monkeypatch.setattr(user_db, "_public_host", lambda h: True)
    monkeypatch.setattr(user_db, "test", lambda url: {"version": "16.4"})
    assert client.get("/api/me/database").get_json() == {"success": True, "available": True, "connected": False}
    bad = client.put("/api/me/database", json={"url": "not a link"})
    assert bad.status_code == 400
    r = client.put("/api/me/database", json={"url": "postgresql://u:pw123456@ep-x.neon.tech/neondb"}).get_json()
    assert r["connected"] and r["host"] == "ep-x.neon.tech" and "pw123456" not in str(r)
    got = client.get("/api/me/database").get_json()
    assert got["connected"] and "pw123456" not in str(got)

    # deploying passes the link to Render as the site's DATABASE_URL, never into the files
    name = client.post("/api/generate", json={"projectName": "Gem Shop", "description": "A jewellery shop",
                                              "mode": "studio"}).get_json()["projectName"]
    seen = {}

    class FakeRender:
        def __init__(self, key):
            pass

        def deploy_repo(self, name, repo_url, branch="main", env=None):
            seen["env"] = env
            return {"serviceId": "srv", "deployId": "d1", "url": "https://gem.onrender.com", "dashboard": None}
    monkeypatch.setattr(deployer, "RenderClient", FakeRender)
    d = client.post("/api/deploy", json={"projectName": name, "repo": "me/gem-shop", "renderApiKey": "rk"}).get_json()
    assert d["success"] and d["database"]
    assert seen["env"]["DATABASE_URL"].startswith("postgresql://u:pw123456@ep-x.neon.tech/neondb")
    assert seen["env"]["DATABASE_SCHEMA"] == name.lower().replace("-", "_")
    assert client.delete("/api/me/database").get_json()["connected"] is False


def test_no_secret_key_means_not_available(client, monkeypatch):
    monkeypatch.setattr(Config, "SECRET_KEY", "")
    assert client.get("/api/me/database").get_json()["available"] is False
    r = client.put("/api/me/database", json={"url": "postgresql://u:p@h/db"})
    assert r.status_code == 400
