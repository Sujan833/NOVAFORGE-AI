"""Runs the stores against a real PostgreSQL. Skipped unless NOVAFORGE_TEST_DATABASE_URL is set
(GitHub Actions starts a Postgres service for this; locally: a throwaway database)."""
import os
import uuid

import pytest

URL = os.environ.get("NOVAFORGE_TEST_DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not URL, reason="NOVAFORGE_TEST_DATABASE_URL not set")


@pytest.fixture
def fresh_url():
    """A brand-new schema per test so tests never see each other's rows."""
    import psycopg
    schema = "t_" + uuid.uuid4().hex[:10]
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in URL else "?"
    yield f"{URL}{sep}options=-csearch_path%3D{schema}"
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute(f"DROP SCHEMA {schema} CASCADE")


def test_project_store_on_postgres(fresh_url):
    from storage import SQLStore
    s = SQLStore(url=fresh_url)
    assert s.kind == "postgresql"
    s.upsert_project({"name": "Shop", "display_name": "Shop", "features": ["Database"]})
    s.upsert_project({"name": "Shop", "display_name": "Shop 2", "features": ["Auth"]})
    p = s.get_project("Shop")
    assert p["display_name"] == "Shop 2" and p["features"] == ["Auth"]
    assert [x["name"] for x in s.list_projects()] == ["Shop"]
    gid = s.log_generation({"project": "Shop", "request": {"a": 1}, "validation_passed": True})
    assert isinstance(gid, int) and s.list_generations()[0]["request"] == {"a": 1}
    s.log_deployment({"project": "Shop", "provider": "render", "status": "building", "service_id": "srv", "deploy_id": "d1"})
    s.update_deployment_status("srv", "d1", "live", "https://shop.onrender.com")
    d = s.list_deployments()[0]
    assert d["status"] == "live" and d["url"] == "https://shop.onrender.com"
    SQLStore(url=fresh_url)  # creating the tables again is harmless


def test_account_store_on_postgres(fresh_url):
    from accounts import AccountStore
    a = AccountStore(url=fresh_url)
    u = {"uid": "u1", "email": "a@example.com", "name": "A", "picture": "", "emailVerified": True, "provider": "google.com"}
    rec = a.touch_user(u)
    assert rec["role"] == "admin" and rec["emailVerified"] is True   # first user becomes admin
    assert a.touch_user(dict(u, uid="u2", email="b@example.com"))["role"] == "user"
    assert a.update_profile("u1", name="Alice", settings={"theme": "dark"})["settings"] == {"theme": "dark"}
    a.set_owner("Shop", "u1")
    a.set_owner("Shop", "u2")
    assert a.owner("Shop") == "u2" and a.projects_of("u2") == ["Shop"]
    assert a.owned_projects() == {"Shop": "u2"}
    a.add_usage("u1", "build")
    a.add_usage("u1", "build")
    assert a.usage("u1", "build") == 2 and a.usage("u1", "copilot") == 0


def test_project_files_on_postgres(fresh_url, monkeypatch, tmp_path):
    from config import Config
    import filestore
    monkeypatch.setattr(Config, "DATABASE_URL", fresh_url)
    monkeypatch.setattr(Config, "FILES_IN_DB", True)
    pdir = tmp_path / "root" / "Shop"
    (pdir / ".history" / "v1").mkdir(parents=True)
    (pdir / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
    (pdir / ".history" / "v1" / "index.html").write_text("old", encoding="utf-8")
    (pdir / "database.db").write_bytes(b"skip me")
    filestore.sync_project("Shop", pdir)
    import shutil
    shutil.rmtree(tmp_path / "root")
    (tmp_path / "root").mkdir()
    assert filestore.restore_all(tmp_path / "root") == 1
    assert (pdir / "index.html").read_text(encoding="utf-8") == "<h1>hi</h1>"
    assert (pdir / ".history" / "v1" / "index.html").exists() and not (pdir / "database.db").exists()


def test_build_job_on_postgres_with_sign_in(fresh_url, monkeypatch, tmp_path):
    """The hosted setup end to end: sign-in on, everything in PostgreSQL, a background build job."""
    import time
    import accounts
    from config import Config
    from storage import SQLStore
    from conftest import FakeEngine
    monkeypatch.setattr(Config, "DATABASE_URL", fresh_url)
    monkeypatch.setattr(Config, "FILES_IN_DB", True)
    monkeypatch.setattr(Config, "BEHIND_PROXY", True)
    monkeypatch.setattr(Config, "FIREBASE_PROJECT_ID", "novaforge-test")
    monkeypatch.setattr(Config, "FIREBASE_API_KEY", "AIzaTestKeyForFirebase1234567")
    user = {"uid": "u1", "email": "a@example.com", "name": "A", "picture": "", "emailVerified": True,
            "provider": "google.com"}
    monkeypatch.setattr(accounts, "verify_token", lambda tok: dict(user))
    from app import create_app
    c = create_app(engine=FakeEngine([], configured=False), store=SQLStore(url=fresh_url)).test_client()
    hdr = {"Authorization": "Bearer t", "X-Forwarded-For": "203.0.113.5"}
    r = c.post("/api/generate/start", headers=hdr, json={"projectName": "Cafe", "description": "A coffee shop"})
    assert r.status_code == 200, r.get_json()
    jid = r.get_json()["jobId"]
    for _ in range(240):
        d = c.get(f"/api/generate/jobs/{jid}", headers=hdr).get_json()
        if d["status"] != "running":
            break
        time.sleep(0.5)
    assert d["status"] == "done", (d.get("error"), d.get("log"))
    assert [p["name"] for p in c.get("/api/projects", headers=hdr).get_json()["projects"]] == ["Cafe"]


def test_generated_site_saves_to_postgres(fresh_url, tmp_path, monkeypatch):
    """A generated site with DATABASE_URL keeps users, orders and items in its own schema."""
    import importlib.util
    import backend_generator as bg
    code = bg.generate_backend_code("Gem Shop", "ecommerce", ["Authentication", "Admin Dashboard"],
                                    [{"title": "Ring", "price": 50}])
    src = tmp_path / "server.py"
    src.write_text(code, encoding="utf-8")
    monkeypatch.setenv("DATABASE_URL", fresh_url)

    def load():
        spec = importlib.util.spec_from_file_location(f"gen_{id(object())}", src)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.app.test_client()

    c = load()
    assert [i["title"] for i in c.get("/api/items").get_json()] == ["Ring"]
    tok = c.post("/api/auth/signup", json={"email": "a@x.com", "password": "secret1"}).get_json()["token"]
    assert c.post("/api/auth/signup", json={"email": "a@x.com", "password": "secret1"}).status_code == 409
    h = {"Authorization": f"Bearer {tok}"}
    assert c.post("/api/items", headers=h, json={"title": "Earrings", "price": 20}).status_code == 201
    assert c.post("/api/orders", json={"name": "A", "email": "a@x.com", "items": [{"name": "Ring", "price": 50, "qty": 2}]}).status_code == 201
    assert c.post("/api/contact", json={"name": "A", "email": "a@x.com", "message": "hi"}).status_code == 201
    # a restart (new process, same database) keeps everything
    c2 = load()
    assert c2.post("/api/auth/login", json={"email": "a@x.com", "password": "secret1"}).status_code == 200
    stats = c2.get("/api/admin/stats", headers=h).get_json()
    assert stats == {"items": 2, "users": 1, "messages": 1, "orders": 1}
    assert c2.get("/api/orders", headers=h).get_json()[0]["total"] == 100


def test_user_database_link_check(fresh_url):
    import user_db
    assert user_db.test(fresh_url)["version"]
    bad = fresh_url.replace("novaforge:novaforge@", "novaforge:wrongpass@")
    with pytest.raises(user_db.UserDbError) as e:
        user_db.test(bad)
    assert "wrongpass" not in str(e.value)
