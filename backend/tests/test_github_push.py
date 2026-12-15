"""GitHub push: uses the token's account, creates the repo, remembers it for Deploy (no network)."""
import json

import pytest

import deployer
import project_writer as pw


class Resp:
    def __init__(self, code, data=None):
        self.status_code, self._d, self.text = code, data or {}, json.dumps(data or {})

    def json(self):
        return self._d


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(pw, "project_dir", lambda name: tmp_path / name)
    d = tmp_path / "Deccan-Roasters"
    d.mkdir()
    (d / "index.html").write_text("<html></html>")
    pw.save_metadata(d, {"engine": "gemini"})
    return d


def test_push_uses_token_owner_creates_repo_and_saves(project, monkeypatch):
    calls, pushed = [], []
    monkeypatch.setattr(deployer.requests, "get", lambda url, **k: calls.append(("GET", url)) or (
        Resp(200, {"login": "Sujan833"}) if url.endswith("/user") else Resp(404, {"message": "Not Found"})))
    monkeypatch.setattr(deployer.requests, "post", lambda url, **k: calls.append(("POST", url, k["json"]["name"]))
                        or Resp(201, {"name": k["json"]["name"]}))
    monkeypatch.setattr(deployer, "_git", lambda args, cwd, token_header=None: pushed.append(args) or "")
    res = deployer.push_to_github("Deccan-Roasters", "Sujan883", "Deccan Roasters", "tok")
    assert res["repo"] == "Sujan833/Deccan-Roasters" and res["created"]
    assert "Sujan833" in res["note"]
    assert ("POST", deployer.GITHUB_API + "/user/repos", "Deccan-Roasters") in calls
    assert pushed[-1][2] == "https://github.com/Sujan833/Deccan-Roasters.git"
    assert deployer.load_github_info("Deccan-Roasters")["repo"] == "Sujan833/Deccan-Roasters"
    meta = json.loads((project / "novaforge.json").read_text())
    assert meta["engine"] == "gemini"  # other metadata kept


def test_push_existing_repo_skips_create(project, monkeypatch):
    posts = []
    monkeypatch.setattr(deployer.requests, "get", lambda url, **k:
                        Resp(200, {"login": "Sujan833"}) if url.endswith("/user") else Resp(200, {"name": "x"}))
    monkeypatch.setattr(deployer.requests, "post", lambda *a, **k: posts.append(a) or Resp(201))
    monkeypatch.setattr(deployer, "_git", lambda *a, **k: "")
    res = deployer.push_to_github("Deccan-Roasters", "", "Deccan-Roasters", "tok")
    assert not posts and not res["created"] and res["note"] == ""


def test_bad_token_and_missing_scope_errors(project, monkeypatch):
    monkeypatch.setattr(deployer.requests, "get", lambda url, **k: Resp(401, {"message": "Bad credentials"}))
    with pytest.raises(deployer.DeployError, match="rejected the token"):
        deployer.push_to_github("Deccan-Roasters", "a", "r", "tok")
    monkeypatch.setattr(deployer.requests, "get", lambda url, **k:
                        Resp(200, {"login": "a"}) if url.endswith("/user") else Resp(404))
    monkeypatch.setattr(deployer.requests, "post", lambda *a, **k: Resp(403, {"message": "Resource not accessible"}))
    with pytest.raises(deployer.DeployError, match="repo' scope"):
        deployer.push_to_github("Deccan-Roasters", "a", "r", "tok")


def test_clean_repo_name():
    assert deployer.clean_repo_name("  Deccan Roasters!! ") == "Deccan-Roasters"


def test_deploy_info_saved_and_probe(project, monkeypatch):
    deployer.save_deploy_info("Deccan-Roasters", {"serviceId": "srv-1", "url": "https://x-y.onrender.com", "status": "started"})
    deployer.save_deploy_info("Deccan-Roasters", {"status": "live", "deployId": None})
    d = deployer.load_deploy_info("Deccan-Roasters")
    assert d == {"serviceId": "srv-1", "url": "https://x-y.onrender.com", "status": "live"}
    monkeypatch.setattr(deployer.requests, "get", lambda url, **k: Resp(200))
    assert deployer.probe_live(d["url"])["status"] == "live"
    assert deployer.probe_live("https://evil.example.com") is None


def test_render_status_finds_first_deploy(monkeypatch):
    c = deployer.RenderClient("k")
    def req(method, path, **kw):
        if path.endswith("/deploys"):
            return [{"deploy": {"id": "dep-9"}}]
        if path.endswith("/deploys/dep-9"):
            return {"status": "build_in_progress"}
        return {"serviceDetails": {"url": "https://a.onrender.com"}}
    monkeypatch.setattr(c, "_req", req)
    st = c.status("srv-1", "")
    assert st == {"status": "build_in_progress", "url": "https://a.onrender.com", "deployId": "dep-9", "finishedAt": None}


def test_deploy_resumes_suspended_service(monkeypatch):
    c = deployer.RenderClient("k")
    calls = []
    def req(method, path, **kw):
        calls.append((method, path))
        if path == "/services" and method == "GET":
            return [{"service": {"id": "srv-1", "name": "a-b", "suspended": "suspended", "serviceDetails": {"url": "https://a-b.onrender.com"}}}]
        if path.endswith("/deploys") and method == "POST":
            return {"id": "dep-2"}
        return {}
    monkeypatch.setattr(c, "_req", req)
    res = c.deploy_repo("a-b", "https://github.com/a/b")
    assert ("POST", "/services/srv-1/resume") in calls and res["deployId"] == "dep-2"
    assert calls.index(("POST", "/services/srv-1/resume")) < calls.index(("POST", "/services/srv-1/deploys"))


def test_probe_detects_suspended(monkeypatch):
    class R:
        status_code, text = 503, "<title>Service Suspended</title> This service has been suspended by its owner."
    monkeypatch.setattr(deployer.requests, "get", lambda *a, **k: R())
    assert deployer.probe_live("https://a-b.onrender.com")["status"] == "suspended"


def test_save_deploy_info_skips_unchanged_write(project, monkeypatch):
    deployer.save_deploy_info("Deccan-Roasters", {"serviceId": "srv-1", "status": "live"})
    writes = []
    monkeypatch.setattr(pw, "save_metadata", lambda *a: writes.append(a))
    deployer.save_deploy_info("Deccan-Roasters", {"serviceId": "srv-1", "status": "live", "deployId": None})
    assert writes == []


def test_status_reports_suspended(monkeypatch):
    c = deployer.RenderClient("k")
    monkeypatch.setattr(c, "_req", lambda m, p, **k: {"suspended": "suspended", "serviceDetails": {"url": "https://a.onrender.com"}}
                        if p == "/services/srv-1" else {"status": "live"})
    assert c.status("srv-1", "dep-1")["status"] == "suspended"


def test_push_network_error_is_reported_without_the_token(store, monkeypatch, tmp_path):
    """An unexpected failure (network, timeout) gives a readable reason, not 'Internal server error'."""
    from app import create_app
    from conftest import FakeEngine
    import requests
    c = create_app(engine=FakeEngine([], configured=False), store=store).test_client()
    name = c.post("/api/generate", json={"projectName": "Push Me", "description": "A bakery", "mode": "studio"}).get_json()["projectName"]

    def boom(*a, **k):
        raise requests.ConnectionError("connection reset while using gho_SECRET123")
    monkeypatch.setattr(deployer.requests, "get", boom)
    r = c.post("/api/push-github", json={"projectName": name, "githubUsername": "me", "repoName": "x",
                                         "token": "gho_SECRET123"})
    d = r.get_json()
    assert r.status_code == 502 and "ConnectionError" in d["error"] and "gho_SECRET123" not in d["error"]
