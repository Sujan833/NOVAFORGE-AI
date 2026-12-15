"""Project files kept in the database survive a wiped disk (Render free plan)."""
import json
import shutil

from config import Config
from conftest import GOOD_HTML, FakeEngine


def test_projects_survive_a_wiped_disk(store, monkeypatch, tmp_path):
    monkeypatch.setattr(Config, "DATABASE_URL", "local-sqlite-for-test")  # any non-postgres value = SQLite file
    monkeypatch.setattr(Config, "FILES_IN_DB", True)
    monkeypatch.setattr(Config, "SQLITE_PATH", tmp_path / "files.db")
    import filestore
    from app import create_app
    app = create_app(engine=FakeEngine([GOOD_HTML], configured=True), store=store)
    c = app.test_client()
    c.post("/api/generate", json={"projectName": "Keep-Me", "description": "jewelry shop", "features": ["Database"]})
    app.extensions["novaforge"]["engine"].engine.responses = [json.dumps(
        {"summary": "note", "edits": [{"find": "</main>", "replace": "<p>Saved in DB</p></main>"}]})]
    assert c.post("/api/copilot-modify", json={"projectName": "Keep-Me", "instruction": "add note"}).get_json()["success"]
    before = c.get("/api/projects/Keep-Me").get_json()["code"]

    shutil.rmtree(Config.GENERATED_ROOT)          # the host restarts with an empty disk
    Config.GENERATED_ROOT.mkdir()
    assert c.get("/api/projects/Keep-Me").status_code == 404
    c2 = create_app(engine=FakeEngine([], configured=False), store=store).test_client()  # restart restores
    after = c2.get("/api/projects/Keep-Me").get_json()["code"]
    assert after["html"] == before["html"] and "Saved in DB" in after["html"]
    assert len(c2.get("/api/projects/Keep-Me/history").get_json()["versions"]) == 1
    assert c2.post("/api/projects/Keep-Me/undo").get_json()["success"]
    # the undone snapshot is gone from the database too
    shutil.rmtree(Config.GENERATED_ROOT); Config.GENERATED_ROOT.mkdir()
    assert filestore.restore_all(Config.GENERATED_ROOT) == 1
    assert not (Config.GENERATED_ROOT / "Keep-Me" / ".history").exists() or \
        not any((Config.GENERATED_ROOT / "Keep-Me" / ".history").iterdir())
