"""Deployment module (report sections 3.2.6 and 5.3).

1. prepare_deploy_target(): clears deploy_target/ and copies the project into it.
2. build_zip():             a downloadable archive of the project.
3. push_to_github():        creates the repository (if needed) and pushes the project.
                            The token is passed as an HTTP header for this one git
                            command only; it is never written to .git/config.
4. RenderClient:            creates or re-deploys a Render web service from that
                            repository using render.yaml's build/start commands,
                            and reports deploy status.
"""

import base64
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import zipfile
from typing import Optional

import requests

import project_writer as pw
from config import Config

EXCLUDE = {"database.db", "uploads", ".git", "__pycache__", ".history"}
RENDER_API = "https://api.render.com/v1"
GITHUB_API = "https://api.github.com"


class DeployError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _ignore(_dir, names):
    return [n for n in names if n in EXCLUDE]


def prepare_deploy_target(safe_name: str):
    src = pw.project_dir(safe_name)
    if not (src / "index.html").exists():
        raise DeployError("Project not found", 404)
    target = Config.DEPLOY_TARGET
    target.mkdir(parents=True, exist_ok=True)
    for item in target.iterdir():  # remove previous deployment so projects never mix
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
    for item in src.iterdir():
        if item.name in EXCLUDE:
            continue
        if item.is_dir():
            shutil.copytree(item, target / item.name, ignore=_ignore)
        else:
            shutil.copy2(item, target / item.name)
    return target


def build_zip(safe_name: str) -> bytes:
    src = pw.project_dir(safe_name)
    if not src.exists():
        raise DeployError("Project not found", 404)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d not in EXCLUDE]
            for f in files:
                if f in EXCLUDE:
                    continue
                full = os.path.join(root, f)
                zf.write(full, os.path.join(safe_name, os.path.relpath(full, src)))
    return buf.getvalue()


# ---------------------------------------------------------------- GitHub
_REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_USER_RE = re.compile(r"^[A-Za-z0-9-]{1,39}$")


def _git(args, cwd, token_header: Optional[str] = None):
    cmd = ["git"]
    if token_header:
        cmd += ["-c", f"http.extraHeader=Authorization: Basic {token_header}"]
    cmd += args
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120, env=env)
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or "").replace(token_header or "\0", "***")
        raise DeployError(f"git {args[0]} failed: {msg.strip()[:400]}", 502)
    return proc.stdout


def clean_repo_name(name: str) -> str:
    """'Deccan Roasters' -> 'Deccan-Roasters' (GitHub allows letters, digits, '.', '-' and '_')."""
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", (name or "").strip()).strip("-.")
    return re.sub(r"-{2,}", "-", name)[:100]


def _gh_error(r, action: str) -> DeployError:
    try:
        msg = r.json().get("message", "")
    except ValueError:
        msg = r.text[:200]
    if r.status_code == 401:
        return DeployError("GitHub rejected the token (401). Check that you copied the whole token and it has not "
                           "expired.", 401)
    if r.status_code in (403, 404):
        return DeployError(f"GitHub refused to {action} ({r.status_code}: {msg}). A classic token needs the 'repo' "
                           "scope; a fine-grained token needs 'Administration' and 'Contents' set to Read and write.",
                           403)
    return DeployError(f"GitHub could not {action} ({r.status_code}: {msg[:200]})", 502)


def save_github_info(safe_name: str, info: dict):
    """Remember the pushed repo in the project's novaforge.json so Deploy works after a reload."""
    pdir = pw.project_dir(safe_name)
    meta_file = pdir / "novaforge.json"
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    except ValueError:
        meta = {}
    meta["github"] = info
    pw.save_metadata(pdir, meta)


def save_deploy_info(safe_name: str, info: dict):
    """Remember the Render service/deploy/live URL with the project so the UI can show it after a reload."""
    pdir = pw.project_dir(safe_name)
    meta_file = pdir / "novaforge.json"
    if not pdir.exists():
        return
    try:
        meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    except ValueError:
        meta = {}
    new = dict(meta.get("deploy") or {}, **{k: v for k, v in info.items() if v is not None})
    if new == meta.get("deploy"):
        return  # unchanged: don't touch the file (file watchers such as Live Server reload the page on writes)
    meta["deploy"] = new
    pw.save_metadata(pdir, meta)


def load_deploy_info(safe_name: str) -> dict:
    meta_file = pw.project_dir(safe_name) / "novaforge.json"
    try:
        return (json.loads(meta_file.read_text(encoding="utf-8")) or {}).get("deploy") or {}
    except (OSError, ValueError):
        return {}


def probe_live(url: str):
    """Keyless status check: is the deployed site answering yet? Returns None if there is no URL."""
    if not url or not re.match(r"^https://[a-z0-9.-]+\.onrender\.com/?$", url):
        return None
    status = "build_in_progress"
    try:
        r = requests.get(url.rstrip("/") + "/api/health", timeout=15)
        if r.status_code == 200:
            status = "live"
        elif "suspended" in r.text[:2000].lower():
            status = "suspended"
    except requests.RequestException:
        pass
    return {"status": status, "url": url, "deployId": None, "finishedAt": None}


def load_github_info(safe_name: str) -> dict:
    meta_file = pw.project_dir(safe_name) / "novaforge.json"
    try:
        return (json.loads(meta_file.read_text(encoding="utf-8")) or {}).get("github") or {}
    except (OSError, ValueError):
        return {}


def push_to_github(safe_name: str, username: str, repo: str, token: str, private: bool = False) -> dict:
    typed_user = (username or Config.GITHUB_USERNAME or "").strip().lstrip("@")
    token = (token or Config.GITHUB_TOKEN or "").strip()
    repo = clean_repo_name(repo or safe_name)
    if not repo:
        raise DeployError("Repository name may only contain letters, digits, '.', '-' and '_'")
    if not token:
        raise DeployError("A GitHub personal access token is required", 401)
    if not shutil.which("git"):
        raise DeployError("git is not installed on the server", 500)
    src = pw.project_dir(safe_name)
    if not (src / "index.html").exists():
        raise DeployError("Project not found", 404)

    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "NovaForge"}
    # The token decides which account owns the repo, so ask GitHub instead of trusting the typed name.
    me = requests.get(f"{GITHUB_API}/user", headers=headers, timeout=20)
    if me.status_code != 200:
        raise _gh_error(me, "read the account for this token")
    login = me.json().get("login") or typed_user
    note = ""
    if typed_user and typed_user.lower() != login.lower():
        note = f"The token belongs to '{login}', not '{typed_user}', so the repo was created under '{login}'."

    created = False
    existing = requests.get(f"{GITHUB_API}/repos/{login}/{repo}", headers=headers, timeout=20)
    if existing.status_code == 404:
        r = requests.post(f"{GITHUB_API}/user/repos", headers=headers, timeout=20,
                          json={"name": repo, "private": private, "auto_init": False,
                                "description": "Built with NovaForge"})
        if r.status_code == 201:
            created = True
            repo = r.json().get("name", repo)
        elif r.status_code != 422:  # 422: it exists after all
            raise _gh_error(r, "create the repository")
    elif existing.status_code != 200:
        raise _gh_error(existing, "check the repository")

    basic = base64.b64encode(f"{login}:{token}".encode()).decode()
    with tempfile.TemporaryDirectory(prefix="nf-push-") as tmp:
        work = os.path.join(tmp, "repo")
        shutil.copytree(src, work, ignore=_ignore)
        _git(["init", "-b", "main"], work)
        _git(["add", "--all"], work)
        _git(["-c", "user.name=NovaForge", "-c", "user.email=novaforge@users.noreply.github.com",
              "commit", "-m", "Deploy from NovaForge"], work)
        remote = f"https://github.com/{login}/{repo}.git"
        last = None
        for attempt in range(3):  # a just-created repo can take a moment to accept pushes
            try:
                # force: the generated project is the source of truth for this repo
                _git(["push", "--force", remote, "main"], work, token_header=basic)
                last = None
                break
            except DeployError as exc:
                last = exc
                if "not found" not in str(exc).lower():
                    break
                time.sleep(2 + attempt * 2)
        if last:
            raise last
    info = {"repo": f"{login}/{repo}", "repoUrl": f"https://github.com/{login}/{repo}", "branch": "main",
            "owner": login, "created": created, "pushedAt": int(time.time())}
    save_github_info(safe_name, info)
    return dict(info, note=note)


# ---------------------------------------------------------------- Render
class RenderClient:
    def __init__(self, api_key: str):
        if not api_key:
            raise DeployError("Render API key required (RENDER_API_KEY in backend/.env or entered in the UI)", 401)
        self.headers = {"Authorization": f"Bearer {api_key}", "Accept": "application/json",
                        "Content-Type": "application/json"}

    def _req(self, method, path, **kw):
        r = requests.request(method, RENDER_API + path, headers=self.headers, timeout=30, **kw)
        if r.status_code == 401:
            raise DeployError("Render rejected the API key (401)", 401)
        if r.status_code == 429:
            raise DeployError("Render API rate limit hit; try again in a minute", 429)
        if not r.ok:
            raise DeployError(f"Render API {method} {path} failed ({r.status_code}): {r.text[:300]}", 502)
        return r.json() if r.text else {}

    def owner_id(self) -> str:
        data = self._req("GET", "/owners", params={"limit": 20})
        for entry in data if isinstance(data, list) else []:
            owner = entry.get("owner", entry)
            if owner.get("id"):
                return owner["id"]
        raise DeployError("No Render workspace found for this API key", 502)

    def find_service(self, name: str):
        data = self._req("GET", "/services", params={"name": name, "limit": 20})
        for entry in data if isinstance(data, list) else []:
            svc = entry.get("service", entry)
            if svc.get("name") == name:
                return svc
        return None

    def set_env(self, service_id: str, env: dict):
        """Set (or replace) environment variables of an existing service; they apply on the next deploy."""
        for key, value in (env or {}).items():
            self._req("PUT", f"/services/{service_id}/env-vars/{key}", json={"value": value})

    def deploy_repo(self, name: str, repo_url: str, branch: str = "main", env: Optional[dict] = None) -> dict:
        name = re.sub(r"[^a-z0-9-]", "-", name.lower()).strip("-")[:60] or "novaforge-app"
        svc = self.find_service(name)
        if svc:
            if env:
                self.set_env(svc["id"], env)
            resumed = False
            if svc.get("suspended") == "suspended":
                # A suspended service refuses deploys ("cannot deploy suspended service"): resume it first.
                self._req("POST", f"/services/{svc['id']}/resume")
                resumed = True
            dep = None
            for attempt in range(6):  # resume is asynchronous (202): give it a few seconds
                try:
                    dep = self._req("POST", f"/services/{svc['id']}/deploys", json={"clearCache": "do_not_clear"})
                    break
                except DeployError as exc:
                    if "suspended" not in str(exc).lower() or attempt == 5:
                        raise
                    if not resumed:
                        self._req("POST", f"/services/{svc['id']}/resume")
                        resumed = True
                    time.sleep(3)
            service_id, deploy_id = svc["id"], dep.get("id")
        else:
            payload = {
                "type": "web_service",
                "name": name,
                "ownerId": self.owner_id(),
                "repo": repo_url,
                "branch": branch,
                "autoDeploy": "yes",
                "envVars": [{"key": k, "value": v} for k, v in (env or {}).items()],
                "serviceDetails": {
                    "runtime": "python",
                    "plan": Config.RENDER_PLAN,
                    "region": Config.RENDER_REGION,
                    "healthCheckPath": "/api/health",
                    "envSpecificDetails": {
                        "buildCommand": "pip install -r requirements.txt",
                        "startCommand": "gunicorn server:app",
                    },
                },
            }
            created = self._req("POST", "/services", json=payload)
            svc = created.get("service", created)
            service_id, deploy_id = svc.get("id"), created.get("deployId")
        if service_id and not deploy_id:
            deploy_id = self.latest_deploy_id(service_id)
        url = (svc.get("serviceDetails") or {}).get("url") or f"https://{name}.onrender.com"
        dashboard = svc.get("dashboardUrl") or (f"https://dashboard.render.com/web/{service_id}" if service_id else None)
        return {"serviceId": service_id, "deployId": deploy_id, "url": url, "dashboard": dashboard}

    def latest_deploy_id(self, service_id: str):
        """A new service's first deploy is not always in the create response: look it up."""
        try:
            data = self._req("GET", f"/services/{service_id}/deploys", params={"limit": 1})
        except DeployError:
            return None
        for entry in data if isinstance(data, list) else []:
            dep = entry.get("deploy", entry)
            if dep.get("id"):
                return dep["id"]
        return None

    def status(self, service_id: str, deploy_id: str = "") -> dict:
        if not re.match(r"^[A-Za-z0-9_-]+$", service_id or ""):
            raise DeployError("invalid service_id")
        if deploy_id and not re.match(r"^[A-Za-z0-9_-]+$", deploy_id):
            raise DeployError("invalid deploy_id")
        deploy_id = deploy_id or self.latest_deploy_id(service_id)
        svc = self._req("GET", f"/services/{service_id}")
        url = (svc.get("serviceDetails") or {}).get("url")
        if svc.get("suspended") == "suspended":
            # the last deploy still says "live", but the service is switched off
            return {"status": "suspended", "url": url, "deployId": deploy_id, "finishedAt": None}
        if not deploy_id:
            return {"status": "created", "url": url, "deployId": None, "finishedAt": None}
        dep = self._req("GET", f"/services/{service_id}/deploys/{deploy_id}")
        dep = dep.get("deploy", dep)
        return {"status": dep.get("status", "unknown"), "url": url, "deployId": deploy_id,
                "finishedAt": dep.get("finishedAt")}


TERMINAL_OK = {"live"}
TERMINAL_FAIL = {"build_failed", "update_failed", "canceled", "deactivated", "pre_deploy_failed", "failed"}
