import io
import zipfile

import pytest

from conftest import GOOD_HTML, FakeEngine
from config import Config


@pytest.fixture
def client(store):
    from app import create_app
    engine = FakeEngine([GOOD_HTML] * 5)
    app = create_app(engine=engine, store=store)
    app.testing = True
    return app.test_client()


def gen(client, name="Api Test"):
    return client.post("/api/generate", json={"projectName": name, "projectType": "fullstack",
                                              "description": "task tracker with login"})


def test_health_and_ui(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.get_json()["status"] == "running"
    assert client.get("/").status_code == 200
    assert client.get("/app.js").status_code == 200
    assert client.get("/config.py").status_code == 404  # backend source is never served


def test_generate_list_load_download(client):
    r = gen(client)
    data = r.get_json()
    assert r.status_code == 200 and data["success"], data
    assert data["projectName"] == "Api-Test"
    assert client.get("/api/projects").get_json()["projects"] == ["Api-Test"]
    loaded = client.get("/api/projects/Api-Test").get_json()
    assert loaded["success"] and loaded["validation"]["passed"]
    z = client.get("/api/projects/Api-Test/download")
    names = zipfile.ZipFile(io.BytesIO(z.data)).namelist()
    assert "Api-Test/server.py" in names and "Api-Test/render.yaml" in names


def test_generate_validation_error(client):
    r = client.post("/api/generate", json={"projectName": "x"})
    assert r.status_code == 400 and not r.get_json()["success"]


def test_deploy_prepare_without_credentials(client):
    gen(client)
    r = client.post("/api/deploy", json={"projectName": "Api-Test"})
    d = r.get_json()
    assert r.status_code == 200 and d["status"] == "prepared"
    assert (Config.DEPLOY_TARGET / "server.py").exists()
    assert not (Config.DEPLOY_TARGET / "database.db").exists()


def test_deploy_status_requires_render_key(client, monkeypatch):
    monkeypatch.setattr(Config, "RENDER_API_KEY", "")
    r = client.get("/api/deploy-status?service_id=srv-1&deploy_id=dep-1")
    assert r.status_code == 401


def test_copilot_modify_with_targeted_edits(client):
    import json as _json
    gen(client)
    edits = _json.dumps({"summary": "Added a free shipping note.",
                         "edits": [{"find": "</main>", "replace": "<p class=\"ship\">Now with free shipping</p></main>"}]})
    client.application.extensions["novaforge"]["engine"].engine.responses = [edits]
    r = client.post("/api/copilot-modify", json={"projectName": "Api-Test", "instruction": "mention free shipping"})
    d = r.get_json()
    assert r.status_code == 200 and d["success"], d
    assert "free shipping" in d["code"]["html"] and "free shipping" in d["assistantMessage"]


def test_copilot_falls_back_to_full_rewrite(client):
    gen(client)
    html = client.get("/api/projects/Api-Test").get_json()["code"]["html"]
    new = html.replace("</main>", "<p>Now with free shipping</p></main>")
    client.application.extensions["novaforge"]["engine"].engine.responses = ["not json", new]
    r = client.post("/api/copilot-modify", json={"projectName": "Api-Test", "instruction": "mention free shipping"})
    d = r.get_json()
    assert r.status_code == 200 and d["success"], d
    assert "free shipping" in d["code"]["html"]


def test_copilot_reports_rate_limit(client):
    gen(client)
    client.application.extensions["novaforge"]["engine"].engine.responses = []

    def boom(*a, **k):
        from ai_engine import AIUnavailableError
        raise AIUnavailableError("429 RESOURCE_EXHAUSTED quota exceeded")
    client.application.extensions["novaforge"]["engine"].engine.generate = boom
    r = client.post("/api/copilot-modify", json={"projectName": "Api-Test", "instruction": "mention free shipping"})
    d = r.get_json()
    assert r.status_code == 502 and d["aiStatus"]["kind"] == "rate_limit" and "not changed" in d["error"]


def test_add_image(client):
    gen(client)
    r = client.post("/api/add-feature-with-image", json={
        "projectName": "Api-Test", "featureDescription": "products photo",
        "imageData": "data:image/png;base64,iVBORw0KGgo="})
    assert r.status_code == 200 and "data:image/png" in r.get_json()["code"]["html"]
    bad = client.post("/api/add-feature-with-image", json={"projectName": "Api-Test", "imageData": "https://x/y.png"})
    assert bad.status_code == 400


def test_metrics(client):
    gen(client)
    m = client.get("/api/metrics").get_json()
    assert m["generations"] == 1 and m["functionalAccuracy"] == 100.0


def test_api_token_enforced(client, monkeypatch):
    monkeypatch.setattr(Config, "API_TOKEN", "s3cret")
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"X-API-Key": "s3cret"}).status_code == 200


def test_project_name_cannot_escape(client):
    r = client.get("/api/projects/..%2F..%2Fconfig")
    assert r.status_code == 404


def test_ai_key_settings(client, monkeypatch, tmp_path):
    import settings_store
    from ai_engine import EngineManager
    env = tmp_path / ".env"
    monkeypatch.setattr(settings_store, "ENV_PATH", env)
    tested = {}

    def fake_configure(self, provider, key, model=None):
        tested["provider"] = provider
        fe = FakeEngine([GOOD_HTML])
        fe.api_key = key
        return provider, fe

    monkeypatch.setattr(EngineManager, "configure", fake_configure)
    r = client.post("/api/settings/ai", json={"apiKey": "sk-or-v1-abcdefghijkl", "provider": "auto"})
    d = r.get_json()
    assert r.status_code == 200 and d["success"] and d["provider"] == "openrouter", d
    assert "OPENROUTER_API_KEY=sk-or-v1-abcdefghijkl" in env.read_text()
    s = client.get("/api/settings/ai").get_json()
    assert s["provider"] == "openrouter" and s["configured"] and "abcdefghijkl" not in s["maskedKey"]
    assert client.post("/api/settings/ai", json={"apiKey": "has space"}).status_code == 400
    assert client.delete("/api/settings/ai").get_json()["success"]
    assert not client.get("/api/settings/ai").get_json()["configured"]


def test_detect_provider():
    from ai_engine import detect_provider
    assert detect_provider("sk-or-v1-x") == "openrouter"
    assert detect_provider("AIzaSyX") == "gemini"


def test_generate_job_runs_in_background(client):
    import time as _t
    r = client.post("/api/generate/start", json={"projectName": "Job Test", "projectType": "auto",
                                                 "description": "task tracker with login", "mode": "studio"})
    job = r.get_json()
    assert r.status_code == 200 and job["success"]
    for _ in range(120):
        d = client.get(f"/api/generate/jobs/{job['jobId']}").get_json()
        if d["status"] != "running":
            break
        _t.sleep(0.5)
    assert d["status"] == "done", d
    assert d["result"]["success"] and d["result"]["aiStatus"]["kind"] == "studio" and d["log"]
    assert client.get("/api/generate/jobs/nope").status_code == 404


def test_ai_errors_are_explained():
    from ai_engine import classify_ai_error
    assert classify_ai_error("429 RESOURCE_EXHAUSTED GenerateRequestsPerDayPerProjectPerModel", "gemini")["kind"] == "quota_daily"
    assert classify_ai_error("429 RESOURCE_EXHAUSTED", "gemini")["kind"] == "rate_limit"
    assert classify_ai_error("400 API key not valid")["kind"] == "invalid_key"
    assert classify_ai_error("503 UNAVAILABLE")["kind"] == "overloaded"


def test_ai_key_on_hosted_server_is_not_written_to_disk(client, monkeypatch, tmp_path):
    """On Render/a VM the key is used right away and the admin is told to put it in the host's environment."""
    import settings_store
    from ai_engine import EngineManager
    env = tmp_path / ".env"
    monkeypatch.setattr(settings_store, "ENV_PATH", env)
    monkeypatch.setattr(Config, "BEHIND_PROXY", True)
    monkeypatch.setattr(Config, "API_TOKEN", "tok")

    def fake_configure(self, provider, key, model=None):
        fe = FakeEngine([GOOD_HTML])
        fe.api_key = key
        return provider, fe

    monkeypatch.setattr(EngineManager, "configure", fake_configure)
    hdr = {"X-API-Key": "tok"}
    d = client.post("/api/settings/ai", headers=hdr, json={"apiKey": "AIzaHostedKey123456", "provider": "gemini"}).get_json()
    assert d["success"] and not d["saved"] and "GEMINI_API_KEY" in d["note"] and not env.exists()
    s = client.get("/api/settings/ai", headers=hdr).get_json()
    assert s["configured"] and s["hosted"]
    assert client.delete("/api/settings/ai", headers=hdr).get_json()["success"] and not env.exists()


def test_database_outage_is_explained(client, monkeypatch):
    """A database that cannot be reached gives a readable 503, not 'Internal server error'."""
    from db import DatabaseUnavailable
    store = client.application.extensions["novaforge"]["store"]

    def down(*a, **k):
        raise DatabaseUnavailable("The database is not reachable right now. Please try again in a minute.")
    monkeypatch.setattr(store, "list_projects", down)
    r = client.get("/api/projects")
    assert r.status_code == 503 and "not reachable" in r.get_json()["error"]
