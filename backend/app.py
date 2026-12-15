"""NovaForge - Automated Web Application Builder (Flask backend).

Run:  python app.py      then open http://localhost:5000
      (or start.ps1 / start.bat in the project root)
"""

import os
import pathlib
import subprocess
import sys


def _ensure_project_venv():
    """`python app.py` from any environment (e.g. the old Python 3.10 `venv`) relaunches itself
    with backend/.venv, where the right versions of google-genai, pydantic and httpx are installed."""
    if __name__ != "__main__" or os.environ.get("NOVAFORGE_NO_REEXEC"):
        return
    here = pathlib.Path(__file__).resolve().parent
    venv_dir = here / ".venv"
    venv_py = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not venv_py.exists():
        if sys.version_info < (3, 11):
            print("WARNING: Python 3.11+ is needed for the Gemini SDK. Create backend/.venv with Python 3.11+ "
                  "(see README) and install requirements.txt.")
        return
    try:
        if pathlib.Path(sys.prefix).resolve() == venv_dir.resolve():
            return
    except OSError:
        pass
    print(f"NovaForge: you started it with {sys.executable}; switching to {venv_py}")
    env = dict(os.environ, NOVAFORGE_NO_REEXEC="1")
    try:
        code = subprocess.call([str(venv_py), str(here / "app.py"), *sys.argv[1:]], env=env, cwd=str(here))
    except KeyboardInterrupt:
        code = 0
    raise SystemExit(code)


_ensure_project_venv()

import hmac
import io
import json
import threading
import time
import traceback
import uuid

from flask import Flask, abort, jsonify, request, send_file, send_from_directory
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

import copilot
import deployer
import metrics as metrics_mod
import project_writer as pw
from ai_engine import AIUnavailableError, EngineManager, GeminiEngine, detect_provider
from config import Config
from pipeline import GenerationPipeline
from prompt_builder import PROJECT_TYPES, safe_project_name
from storage import create_store
import accounts
import user_db
from flask import g

VERSION = "2.0.0"
PUBLIC_API = {"/api/health", "/api/auth/config"}


def create_app(engine: GeminiEngine = None, store=None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_CONTENT_LENGTH
    CORS(app, resources={r"/api/*": {"origins": Config.CORS_ORIGINS}},
         allow_headers=["Content-Type", "X-API-Key", "X-Render-Api-Key", "Authorization"])

    Config.GENERATED_ROOT.mkdir(parents=True, exist_ok=True)
    Config.DEPLOY_TARGET.mkdir(parents=True, exist_ok=True)
    import filestore
    if filestore.enabled():
        print(f"[filestore] restored {filestore.restore_all(Config.GENERATED_ROOT)} project(s) from the database")
    engine = EngineManager(engine)
    store = store or create_store()
    pipeline = GenerationPipeline(engine, store)
    accts = accounts.AccountStore()
    app.extensions["novaforge"] = {"engine": engine, "store": store, "pipeline": pipeline, "accounts": accts}
    _profiles = {}  # uid -> (record, refreshed_at): avoid a database write on every request

    # ------------------------------------------------------------ security
    @app.before_request
    def require_token():
        if request.method == "OPTIONS":
            return None
        if (Config.BEHIND_PROXY and not Config.API_TOKEN and not accounts.enabled()
                and request.path.startswith("/api/") and request.path not in PUBLIC_API):
            # a public server with no sign-in would let anyone spend the owner's AI key
            return jsonify(success=False, error="This NovaForge server is not set up yet: add the FIREBASE_* "
                                                "settings (or NOVAFORGE_API_TOKEN) and restart it."), 503
        if not Config.API_TOKEN:
            return None
        if request.path.startswith("/api/") and request.path not in PUBLIC_API:
            supplied = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(supplied, Config.API_TOKEN):
                return jsonify(success=False, error="Missing or invalid X-API-Key"), 401
        return None

    @app.before_request
    def require_user():
        """With Firebase configured, every API call (except health / auth config) needs a signed-in user."""
        g.user = None
        if not accounts.enabled() or request.method == "OPTIONS":
            return None
        if not request.path.startswith("/api/") or request.path in PUBLIC_API:
            return None
        header = request.headers.get("Authorization", "")
        token = header[7:].strip() if header.startswith("Bearer ") else ""
        try:
            claims = accounts.verify_token(token)
        except accounts.AuthError as exc:
            return jsonify(success=False, error=str(exc), authRequired=True), exc.status
        hit = _profiles.get(claims["uid"])
        if not hit or time.time() - hit[1] > 600 or hit[0].get("emailVerified") != claims["emailVerified"]:
            hit = (accts.touch_user(claims), time.time())
            _profiles[claims["uid"]] = hit
        g.user = dict(hit[0], provider=claims["provider"], emailVerified=claims["emailVerified"])
        return None

    def is_local_request() -> bool:
        """True only for a browser on this computer. Behind a reverse proxy (Caddy/nginx) every visitor
        arrives from 127.0.0.1, so proxied requests and NOVAFORGE_BEHIND_PROXY never count as local."""
        if Config.BEHIND_PROXY:
            return False
        if any(request.headers.get(h) for h in ("X-Forwarded-For", "X-Real-IP", "Forwarded")):
            return False
        return request.remote_addr in ("127.0.0.1", "::1", "localhost")

    def uid():
        return g.user["uid"] if getattr(g, "user", None) else None

    def is_admin():
        return not accounts.enabled() or bool(getattr(g, "user", None) and g.user.get("role") == "admin")

    def can_access(safe: str) -> bool:
        if not accounts.enabled():
            return True
        owner = accts.owner(safe)
        return owner == uid() or is_admin()

    def guard(safe: str):
        if not can_access(safe):
            abort(404, "Project not found")
        return safe

    def check_quota(kind: str, limit: int):
        if not accounts.enabled() or is_admin() or not limit:
            return None
        if Config.REQUIRE_VERIFIED_EMAIL and g.user.get("provider") == "password" and not g.user.get("emailVerified"):
            return jsonify(success=False, error="Please verify your email first: open the link we sent you, then "
                                                "click 'I've verified' in your profile.", needsVerification=True), 403
        used = accts.usage(uid(), kind)
        if used >= limit:
            what = "website builds" if kind == "build" else "Copilot edits"
            return jsonify(success=False, error=f"You have used today's {limit} free {what}. "
                                                "The limit resets at midnight UTC."), 429
        return None

    def free_project_name(raw) -> str:
        """Another user's project with the same name is never overwritten: pick Name-2, Name-3..."""
        base = safe_project_name(str(raw or "Website"))
        if not accounts.enabled():
            return base
        name, n = base, 1
        while True:
            owner = accts.owner(name)
            exists = pw.project_dir(name).exists()
            if (owner is None and not exists) or owner == uid() or (owner is None and exists and is_admin()):
                return name
            n += 1
            name = f"{base[:56]}-{n}"

    @app.after_request
    def security_headers(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.path == "/" or request.path.endswith(".html"):
            resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        return resp

    @app.errorhandler(Exception)
    def handle_error(e):
        if isinstance(e, HTTPException):
            return jsonify(success=False, error=e.description), e.code
        traceback.print_exc()
        from db import DatabaseUnavailable
        if isinstance(e, DatabaseUnavailable):
            return jsonify(success=False, error=str(e)), 503
        msg = "Internal server error"
        if is_admin() or not Config.BEHIND_PROXY:
            # the owner sees what broke (on a public server other users still get the generic text)
            msg += f": {type(e).__name__}: {str(e)[:300]}"
        return jsonify(success=False, error=msg), 500

    def body() -> dict:
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    def project_name_arg(raw) -> str:
        if not raw or not str(raw).strip():
            abort(400, "projectName is required")
        return safe_project_name(str(raw))

    # ------------------------------------------------------------ frontend
    @app.route("/")
    def ui_index():
        return send_from_directory(Config.FRONTEND_DIR, "index.html")

    @app.route("/<path:filename>")
    def ui_static(filename):
        if filename.startswith("api/") or filename not in {"app.js", "auth.js", "icons.js", "neural.js", "style.css", "index.html", "logo.png", "favicon.png"}:
            abort(404)
        return send_from_directory(Config.FRONTEND_DIR, filename)

    # ------------------------------------------------------------ system
    @app.route("/api/health")
    def health():
        return jsonify(
            status="running", service="NovaForge AI Web Application Builder", version=VERSION,
            aiConfigured=engine.configured, model=engine.model_name, provider=engine.provider, storage=store.kind,
            authRequired=bool(Config.API_TOKEN), projectTypes=sorted(PROJECT_TYPES),
        )

    @app.route("/api/test-ai", methods=["GET", "POST"])
    def test_ai():
        result = engine.test_connection()
        return jsonify(success=result["ok"], **result), (200 if result["ok"] else 503)

    # ------------------------------------------------------------ accounts (Firebase)
    @app.route("/api/auth/config", methods=["GET"])
    def auth_config():
        local = is_local_request()
        return jsonify(success=True, enabled=accounts.enabled(),
                       config=accounts.public_config() if accounts.enabled() else None,
                       canSetup=(not accounts.enabled() and local))

    @app.route("/api/auth/config", methods=["POST"])
    def set_auth_config():
        local = is_local_request()
        if accounts.enabled() and not is_admin():
            return jsonify(success=False, error="Only an admin can change sign-in settings"), 403
        if not accounts.enabled() and not local:
            return jsonify(success=False, error="Sign-in can only be set up from this computer"), 403
        data = body()
        vals = {k: str(data.get(k) or "").strip() for k in ("apiKey", "authDomain", "projectId", "appId")}
        import re as _re
        if not _re.match(r"^[A-Za-z0-9_-]{20,60}$", vals["apiKey"]) or not _re.match(r"^[a-z0-9-]{4,40}$", vals["projectId"]):
            return jsonify(success=False, error="Paste the apiKey and projectId from Firebase project settings"), 400
        vals["authDomain"] = vals["authDomain"] or f"{vals['projectId']}.firebaseapp.com"
        from settings_store import save_env
        env = {"FIREBASE_API_KEY": vals["apiKey"], "FIREBASE_AUTH_DOMAIN": vals["authDomain"],
               "FIREBASE_PROJECT_ID": vals["projectId"], "FIREBASE_APP_ID": vals["appId"]}
        if data.get("adminEmail"):
            env["NOVAFORGE_ADMIN_EMAILS"] = str(data["adminEmail"]).strip().lower()[:200]
            Config.ADMIN_EMAILS = [env["NOVAFORGE_ADMIN_EMAILS"]]
        save_env(env)
        Config.FIREBASE_API_KEY, Config.FIREBASE_AUTH_DOMAIN = vals["apiKey"], vals["authDomain"]
        Config.FIREBASE_PROJECT_ID, Config.FIREBASE_APP_ID = vals["projectId"], vals["appId"]
        return jsonify(success=True, enabled=True, config=accounts.public_config())

    def _profile_payload():
        u = g.user
        mine = accts.projects_of(u["uid"])
        live = 0
        for name in mine:
            try:
                if (deployer.load_deploy_info(name) or {}).get("status") == "live":
                    live += 1
            except Exception:
                pass
        return {"user": {k: u.get(k) for k in ("uid", "email", "name", "picture", "provider", "emailVerified",
                                               "role", "created_at", "last_login", "settings")},
                "stats": {"projects": len(mine), "liveSites": live,
                          "buildsToday": accts.usage(u["uid"], "build"),
                          "buildLimit": 0 if u.get("role") == "admin" else Config.DAILY_BUILD_LIMIT,
                          "copilotToday": accts.usage(u["uid"], "copilot"),
                          "copilotLimit": 0 if u.get("role") == "admin" else Config.DAILY_COPILOT_LIMIT}}

    @app.route("/api/me", methods=["GET"])
    def me():
        if not accounts.enabled():
            return jsonify(success=True, authEnabled=False)
        return jsonify(success=True, authEnabled=True, **_profile_payload())

    @app.route("/api/me", methods=["PUT", "PATCH"])
    def update_me():
        if not accounts.enabled():
            return jsonify(success=False, error="Sign-in is not set up"), 400
        data = body()
        rec = accts.update_profile(uid(), name=data.get("name") if isinstance(data.get("name"), str) else None,
                                   settings=data.get("settings") if isinstance(data.get("settings"), dict) else None)
        _profiles.pop(uid(), None)
        g.user = dict(g.user, **{k: rec[k] for k in ("name", "settings")})
        return jsonify(success=True, **_profile_payload())

    # ------------------------------------------------------------ the user's own database (for their sites)
    def _db_owner():
        return uid() or "local"   # without sign-in, NovaForge is single-user

    def _user_db_url(owner: str):
        token = accts.get_secret(owner, "database_url") if owner else None
        return user_db.decrypt(token) if token else None

    @app.route("/api/me/database", methods=["GET"])
    def my_database():
        url = _user_db_url(_db_owner()) if user_db.available() else None
        out = {"success": True, "available": user_db.available(), "connected": bool(url)}
        if url:
            out.update(user_db.describe(url))
        return jsonify(out)

    @app.route("/api/me/database", methods=["PUT", "POST"])
    def save_my_database():
        try:
            url = user_db.normalize(str(body().get("url") or ""))
            info = user_db.test(url)
            accts.set_secret(_db_owner(), "database_url", user_db.encrypt(url))
        except user_db.UserDbError as exc:
            return jsonify(success=False, error=str(exc)), 400
        return jsonify(success=True, connected=True, **user_db.describe(url), **info)

    @app.route("/api/me/database", methods=["DELETE"])
    def remove_my_database():
        accts.delete_secret(_db_owner(), "database_url")
        return jsonify(success=True, connected=False)

    # ------------------------------------------------------------ AI key settings (API key panel)
    def _local_or_token():
        if accounts.enabled():
            return is_admin()  # with sign-in on, only the admin manages the server's AI keys
        return bool(Config.API_TOKEN) or is_local_request()

    @app.route("/api/settings/ai", methods=["GET"])
    def get_ai_settings():
        return jsonify(success=True, provider=engine.provider, model=engine.model_name,
                       configured=engine.configured, maskedKey=engine.masked_key(),
                       providers=["gemini", "openrouter"], hosted=bool(Config.BEHIND_PROXY))

    @app.route("/api/settings/ai", methods=["POST"])
    def set_ai_settings():
        if not _local_or_token():
            return jsonify(success=False, error="API keys can only be changed from this computer"), 403
        data = body()
        key = str(data.get("apiKey") or "").strip()
        if not key or len(key) > 300 or any(c.isspace() for c in key):
            return jsonify(success=False, error="Paste a valid API key"), 400
        provider = str(data.get("provider") or "auto").lower()
        if provider not in ("gemini", "openrouter"):
            provider = detect_provider(key)
        model = str(data.get("model") or "").strip()[:100] or None
        provider, candidate = engine.configure(provider, key, model)
        test = candidate.test_connection()
        if not test.get("ok"):
            return jsonify(success=False, error="Key test failed: " + str(test.get("error", ""))[:300]), 400
        engine.activate(provider, candidate)
        saved, note = False, ""
        env_name = "OPENROUTER_API_KEY" if provider == "openrouter" else "GEMINI_API_KEY"
        if Config.BEHIND_PROXY:
            # hosted (Render, a VM): the server's disk is not the place for secrets and may be wiped
            note = (f"The key is active now. To keep it after the server restarts, set {env_name} in your "
                    "host's environment settings (Render: service > Environment).")
        elif data.get("remember", True):
            from settings_store import save_env
            updates = {env_name: key, "AI_PROVIDER": provider}
            if model:
                updates["OPENROUTER_MODEL" if provider == "openrouter" else "GEMINI_MODEL"] = model
            try:
                save_env(updates)
                saved = True
            except OSError as exc:
                note = f"The key is active now but could not be saved to backend/.env ({exc.strerror})."
        return jsonify(success=True, provider=provider, model=candidate.model_name, saved=saved, note=note,
                       maskedKey=engine.masked_key(), latencyMs=test.get("latencyMs"))

    @app.route("/api/settings/ai", methods=["DELETE"])
    def clear_ai_settings():
        if not _local_or_token():
            return jsonify(success=False, error="API keys can only be changed from this computer"), 403
        if not Config.BEHIND_PROXY:
            from settings_store import save_env
            try:
                save_env({"GEMINI_API_KEY": "", "OPENROUTER_API_KEY": "", "AI_PROVIDER": ""})
            except OSError:
                pass
        engine.activate("gemini", GeminiEngine(api_key=""))
        return jsonify(success=True)

    @app.route("/api/metrics")
    def get_metrics():
        return jsonify(success=True, **metrics_mod.summarize(store.list_generations(), store.list_deployments()))

    # ------------------------------------------------------------ generation
    @app.route("/api/generate", methods=["POST"])
    def generate():
        payload = body()
        blocked = check_quota("build", Config.DAILY_BUILD_LIMIT)
        if blocked:
            return blocked
        payload["projectName"] = free_project_name(payload.get("projectName"))
        try:
            result = pipeline.run(payload)
            if accounts.enabled():
                accts.set_owner(result.get("projectName") or payload["projectName"], uid())
                accts.add_usage(uid(), "build")
        except ValueError as exc:
            return jsonify(success=False, error=str(exc)), 400
        except AIUnavailableError as exc:
            return jsonify(success=False, error=str(exc)[:400]), 503
        return jsonify(result)

    # --- background generation jobs ------------------------------------------------
    # AI builds take minutes. Running them as jobs means a page reload (for example Live Server
    # auto-reloading) or a slow connection never loses the result: the UI polls and can resume.
    jobs = {}
    jobs_lock = threading.Lock()

    def _run_job(job_id, payload):
        job = jobs[job_id]
        try:
            job["result"] = pipeline.run(payload, log=job["log"])
            if job.get("uid"):
                accts.set_owner(job["result"].get("projectName") or payload["projectName"], job["uid"])
            job["status"] = "done"
        except ValueError as exc:
            job.update(status="error", error=str(exc), code=400)
        except AIUnavailableError as exc:
            from ai_engine import classify_ai_error
            job.update(status="error", error=str(exc)[:400], code=503, aiStatus=classify_ai_error(str(exc)))
        except Exception as exc:  # pragma: no cover - unexpected
            traceback.print_exc()
            job.update(status="error", error=f"Generation failed: {exc}"[:400], code=500)
        finally:
            job["finished"] = time.time()

    @app.route("/api/generate/start", methods=["POST"])
    def generate_start():
        payload = body()
        if not str(payload.get("description") or "").strip():
            return jsonify(success=False, error="Please describe the website you want."), 400
        blocked = check_quota("build", Config.DAILY_BUILD_LIMIT)
        if blocked:
            return blocked
        payload["projectName"] = free_project_name(payload.get("projectName"))
        if accounts.enabled():
            accts.set_owner(payload["projectName"], uid())  # reserve the name for this user now
            accts.add_usage(uid(), "build")
        job_id = uuid.uuid4().hex[:12]
        with jobs_lock:
            # forget jobs older than an hour
            for k in [k for k, j in jobs.items() if j.get("finished") and time.time() - j["finished"] > 3600]:
                jobs.pop(k, None)
            jobs[job_id] = {"status": "running", "log": [], "started": time.time(),
                            "projectName": payload.get("projectName"), "uid": uid()}
        threading.Thread(target=_run_job, args=(job_id, payload), daemon=True).start()
        return jsonify(success=True, jobId=job_id)

    @app.route("/api/generate/jobs/<job_id>")
    def generate_job(job_id):
        job = jobs.get(job_id)
        if job and accounts.enabled() and job.get("uid") != uid() and not is_admin():
            job = None
        if not job:
            return jsonify(success=False, status="missing", error="This build is no longer on the server "
                                                                   "(the server was restarted)."), 404
        out = {"success": True, "status": job["status"], "log": list(job["log"]),
               "elapsed": int(time.time() - job["started"]), "projectName": job.get("projectName")}
        if job["status"] == "done":
            out["result"] = job["result"]
        elif job["status"] == "error":
            out.update(success=False, error=job.get("error"), aiStatus=job.get("aiStatus"))
        return jsonify(out)

    @app.route("/api/projects")
    def list_projects():
        records = {p["name"]: p for p in store.list_projects()}
        names = pw.list_project_dirs()
        if accounts.enabled():
            owners = accts.owned_projects()
            names = [n for n in names if owners.get(n) == uid() or (is_admin())]
        details = []
        for n in names:
            d = dict(records.get(n, {"name": n}))
            try:
                dep = deployer.load_deploy_info(n) or {}
                if dep.get("status") == "live" and dep.get("url"):
                    d["liveUrl"] = dep["url"]
            except Exception:
                pass
            details.append(d)
        return jsonify(success=True, projects=names, details=details)

    @app.route("/api/projects/<name>")
    def load_project(name):
        safe = guard(safe_project_name(name))
        files = pw.read_project(safe)
        if not files:
            return jsonify(success=False, error="Project not found"), 404
        meta = {}
        if files.get("novaforge.json"):
            try:
                meta = json.loads(files["novaforge.json"])
            except ValueError:
                meta = {}
        if not meta.get("deploy"):
            # projects deployed before deploy info was saved: recover it from the deployments log
            try:
                for d in store.list_deployments(200):
                    if d.get("project") == safe and d.get("provider") == "render" and d.get("service_id"):
                        meta["deploy"] = {"serviceId": d["service_id"], "deployId": d.get("deploy_id"),
                                          "url": d.get("url"), "repo": d.get("repo"), "status": d.get("status")}
                        deployer.save_deploy_info(safe, meta["deploy"])
                        break
            except Exception:
                pass
        code = {"html": files.get("index.html", ""), "css": files.get("style.css", ""),
                "js": files.get("app.js", ""), "backend": files.get("server.py", ""),
                "files": {k: v for k, v in files.items() if k != "novaforge.json"}}
        return jsonify(success=True, projectName=safe, code=code, validation=meta.get("validation"),
                       functional=meta.get("functional"), engine=meta.get("engine"),
                       apiContract=meta.get("apiContract"), aiStatus=meta.get("aiStatus"),
                       summary=meta.get("summary"), siteType=meta.get("siteType"), archetype=meta.get("archetype"),
                       model=meta.get("model"), github=meta.get("github"), deploy=meta.get("deploy"))

    @app.route("/api/projects/<name>/download")
    def download_project(name):
        safe = guard(safe_project_name(name))
        data = deployer.build_zip(safe)
        return send_file(io.BytesIO(data), mimetype="application/zip", as_attachment=True,
                         download_name=f"{safe}.zip")

    @app.route("/api/projects/<name>/validate", methods=["POST"])
    def revalidate(name):
        safe = guard(safe_project_name(name))
        files = pw.read_project(safe)
        if not files:
            return jsonify(success=False, error="Project not found"), 404
        import validator as val
        doc = val.join_document(files.get("index.html", ""), files.get("style.css", ""), files.get("app.js", ""))
        report = val.validate(doc, backend_code=files.get("server.py"))
        meta = json.loads(files.get("novaforge.json") or "{}")
        functional = pw.functional_check(pw.project_dir(safe), (meta.get("request") or {}).get("features", []))
        return jsonify(success=True, validation=report.to_dict(), functional=functional)

    # ------------------------------------------------------------ copilot
    def _copilot(fn, *args):
        try:
            return jsonify(fn(*args))
        except copilot.CopilotError as exc:
            return jsonify(success=False, error=str(exc), aiStatus=exc.ai_status), exc.status
        except Exception as exc:  # never a bare HTML 500 for the UI
            traceback.print_exc()
            return jsonify(success=False, error=f"Copilot failed: {type(exc).__name__}: {str(exc)[:300]}"), 500

    @app.route("/api/copilot-modify", methods=["POST"])
    @app.route("/api/add-feature", methods=["POST"])
    def copilot_modify():
        data = body()
        instruction = data.get("instruction") or data.get("featureDescription")
        safe = guard(project_name_arg(data.get("projectName")))
        blocked = check_quota("copilot", Config.DAILY_COPILOT_LIMIT)
        if blocked:
            return blocked
        if accounts.enabled():
            accts.add_usage(uid(), "copilot")
        return _copilot(copilot.modify, safe, instruction, engine)

    @app.route("/api/add-feature-with-image", methods=["POST"])
    def add_feature_with_image():
        data = body()
        return _copilot(copilot.add_image, guard(project_name_arg(data.get("projectName"))),
                        data.get("featureDescription"), data.get("imageData"))

    @app.route("/api/projects/<name>/history")
    def project_history(name):
        safe = guard(safe_project_name(name))
        return jsonify(success=True, versions=copilot.list_versions(safe))

    @app.route("/api/projects/<name>/undo", methods=["POST"])
    def project_undo(name):
        safe = guard(safe_project_name(name))
        return _copilot(copilot.undo, safe)

    # ------------------------------------------------------------ deployment
    def _deploy_error(exc: deployer.DeployError):
        return jsonify(success=False, error=str(exc)), exc.status

    @app.route("/api/deploy/prepare", methods=["POST"])
    def deploy_prepare():
        safe = guard(project_name_arg(body().get("projectName")))
        try:
            target = deployer.prepare_deploy_target(safe)
        except deployer.DeployError as exc:
            return _deploy_error(exc)
        return jsonify(success=True, deployTarget=str(target), files=sorted(p.name for p in target.iterdir()))

    @app.route("/api/push-github", methods=["POST"])
    def push_github():
        data = body()
        safe = guard(project_name_arg(data.get("projectName")))
        try:
            res = deployer.push_to_github(safe, data.get("githubUsername"), data.get("repoName"), data.get("token"),
                                          bool(data.get("private")))
        except deployer.DeployError as exc:
            return _deploy_error(exc)
        except Exception as exc:  # network trouble, git timeouts...: say what happened, never the token
            traceback.print_exc()
            msg = f"{type(exc).__name__}: {exc}"
            tok = str(data.get("token") or "")
            if tok:
                msg = msg.replace(tok, "***")
            return jsonify(success=False, error="The push did not finish: " + msg[:300]), 502
        store.log_deployment({"project": safe, "provider": "github", "status": "pushed", "repo": res["repo"],
                              "url": res["repoUrl"]})
        return jsonify(success=True, repoNameSanitized=res["repo"].split("/", 1)[1], **res)

    @app.route("/api/deploy", methods=["POST"])
    def deploy():
        """Prepare deploy_target, optionally push to GitHub, then deploy on Render."""
        data = body()
        safe = guard(project_name_arg(data.get("projectName") or (data.get("repo") or "").split("/")[-1]))
        steps = []
        try:
            deployer.prepare_deploy_target(safe)
            steps.append("prepared deploy_target")
            repo = (data.get("repo") or "").strip() or deployer.load_github_info(safe).get("repo", "")
            gh = data.get("github") or {}
            if gh.get("token") or (not repo and Config.GITHUB_TOKEN):
                pushed = deployer.push_to_github(safe, gh.get("username"), gh.get("repo") or safe, gh.get("token"))
                repo = pushed["repo"]
                steps.append(f"pushed to {pushed['repoUrl']}")
            if not repo:
                return jsonify(success=True, status="prepared", steps=steps,
                               message="Project prepared in deploy_target. Push it to GitHub to deploy on Render.",
                               downloadUrl=f"/api/projects/{safe}/download")
            api_key = request.headers.get("X-Render-Api-Key") or data.get("renderApiKey") or Config.RENDER_API_KEY
            client = deployer.RenderClient(api_key)
            # the project owner's own database (Profile > My database) becomes the site's DATABASE_URL
            owner = (accts.owner(safe) if accounts.enabled() else None) or _db_owner()
            db_url = _user_db_url(owner) if user_db.available() else None
            env = {"DATABASE_URL": db_url, "DATABASE_SCHEMA": safe.lower().replace("-", "_")} if db_url else None
            res = client.deploy_repo(repo.replace("/", "-"), f"https://github.com/{repo}", env=env)
            steps.append("Render deploy started" + (" (data saved in your database)" if db_url else ""))
        except deployer.DeployError as exc:
            store.log_deployment({"project": safe, "provider": "render", "status": "failed", "detail": str(exc)[:500]})
            if deployer.load_deploy_info(safe):
                deployer.save_deploy_info(safe, {"status": "failed", "error": str(exc)[:300]})
            return _deploy_error(exc)
        store.log_deployment({"project": safe, "provider": "render", "status": "started", "url": res["url"],
                              "repo": repo, "service_id": res["serviceId"], "deploy_id": res["deployId"]})
        deployer.save_deploy_info(safe, {"serviceId": res["serviceId"], "deployId": res["deployId"], "url": res["url"],
                                         "dashboard": res.get("dashboard"), "repo": repo, "status": "started",
                                         "startedAt": int(time.time())})
        return jsonify(success=True, status="started", steps=steps, service_id=res["serviceId"], database=bool(db_url),
                       deploy_id=res["deployId"], service_url=res["url"], dashboard=res.get("dashboard"), repo=repo)

    @app.route("/api/deploy-status")
    def deploy_status():
        service_id = request.args.get("service_id", "")
        deploy_id = request.args.get("deploy_id", "")
        project = request.args.get("project", "")
        if project:
            guard(safe_project_name(project))
        elif accounts.enabled() and not is_admin():
            return jsonify(success=False, error="project is required"), 400
        api_key = request.headers.get("X-Render-Api-Key") or Config.RENDER_API_KEY
        try:
            if not api_key and project:
                # No Render key (e.g. after a reload): check the site itself instead.
                saved = deployer.load_deploy_info(safe_project_name(project))
                st = deployer.probe_live(saved.get("url"))
                if st is None:
                    raise deployer.DeployError("Render API key required to check the deploy status", 401)
            else:
                st = deployer.RenderClient(api_key).status(service_id, deploy_id)
        except deployer.DeployError as exc:
            return _deploy_error(exc)
        status = st["status"]
        if project:
            try:
                deployer.save_deploy_info(safe_project_name(project), {"serviceId": service_id, "deployId": st.get("deployId"),
                                                                       "status": status, "url": st.get("url")})
            except Exception:  # remembering it is best-effort
                pass
        if status in deployer.TERMINAL_OK or status in deployer.TERMINAL_FAIL:
            store.update_deployment_status(service_id, deploy_id,
                                           "live" if status in deployer.TERMINAL_OK else "failed", st.get("url"))
        return jsonify(success=True, deploy={"status": status, "service": {"url": st.get("url")}}, **st)

    return app


app = create_app() if __name__ == "__main__" else None

if __name__ == "__main__":
    print(f"NovaForge running on http://{Config.HOST}:{Config.PORT}")
    if not Config.GEMINI_API_KEY:
        print("WARNING: GEMINI_API_KEY is not set - the offline template engine will be used.")
    app.run(host=Config.HOST, port=Config.PORT, debug=Config.DEBUG)
