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
