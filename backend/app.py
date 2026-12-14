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

VERSION = "2.0.0"
PUBLIC_API = {"/api/health"}


def create_app(engine: GeminiEngine = None, store=None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.config["MAX_CONTENT_LENGTH"] = Config.MAX_CONTENT_LENGTH
    CORS(app, resources={r"/api/*": {"origins": Config.CORS_ORIGINS}},
         allow_headers=["Content-Type", "X-API-Key", "X-Render-Api-Key"])

    Config.GENERATED_ROOT.mkdir(parents=True, exist_ok=True)
    Config.DEPLOY_TARGET.mkdir(parents=True, exist_ok=True)
    engine = EngineManager(engine)
    store = store or create_store()
    pipeline = GenerationPipeline(engine, store)
    app.extensions["novaforge"] = {"engine": engine, "store": store, "pipeline": pipeline}

    # ------------------------------------------------------------ security
    @app.before_request
    def require_token():
        if not Config.API_TOKEN or request.method == "OPTIONS":
            return None
        if request.path.startswith("/api/") and request.path not in PUBLIC_API:
            supplied = request.headers.get("X-API-Key", "")
            if not hmac.compare_digest(supplied, Config.API_TOKEN):
                return jsonify(success=False, error="Missing or invalid X-API-Key"), 401
        return None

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
        return jsonify(success=False, error="Internal server error"), 500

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
        if filename.startswith("api/") or filename not in {"app.js", "style.css", "index.html"}:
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

    # ------------------------------------------------------------ AI key settings (API key panel)
    def _local_or_token():
        return bool(Config.API_TOKEN) or request.remote_addr in ("127.0.0.1", "::1", "localhost")

    @app.route("/api/settings/ai", methods=["GET"])
    def get_ai_settings():
        return jsonify(success=True, provider=engine.provider, model=engine.model_name,
                       configured=engine.configured, maskedKey=engine.masked_key(),
                       providers=["gemini", "openrouter"])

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
        saved = False
        if data.get("remember", True):
            from settings_store import save_env
            env_name = "OPENROUTER_API_KEY" if provider == "openrouter" else "GEMINI_API_KEY"
            updates = {env_name: key, "AI_PROVIDER": provider}
            if model:
                updates["OPENROUTER_MODEL" if provider == "openrouter" else "GEMINI_MODEL"] = model
            save_env(updates)
            saved = True
        return jsonify(success=True, provider=provider, model=candidate.model_name, saved=saved,
                       maskedKey=engine.masked_key(), latencyMs=test.get("latencyMs"))

    @app.route("/api/settings/ai", methods=["DELETE"])
    def clear_ai_settings():
        if not _local_or_token():
            return jsonify(success=False, error="API keys can only be changed from this computer"), 403
        from settings_store import save_env
        save_env({"GEMINI_API_KEY": "", "OPENROUTER_API_KEY": "", "AI_PROVIDER": ""})
        engine.activate("gemini", GeminiEngine(api_key=""))
        return jsonify(success=True)

    @app.route("/api/metrics")
    def get_metrics():
        return jsonify(success=True, **metrics_mod.summarize(store.list_generations(), store.list_deployments()))

    # ------------------------------------------------------------ generation
    @app.route("/api/generate", methods=["POST"])
    def generate():
        try:
            result = pipeline.run(body())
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
        job_id = uuid.uuid4().hex[:12]
        with jobs_lock:
            # forget jobs older than an hour
            for k in [k for k, j in jobs.items() if j.get("finished") and time.time() - j["finished"] > 3600]:
                jobs.pop(k, None)
            jobs[job_id] = {"status": "running", "log": [], "started": time.time(),
                            "projectName": payload.get("projectName")}
        threading.Thread(target=_run_job, args=(job_id, payload), daemon=True).start()
        return jsonify(success=True, jobId=job_id)

    @app.route("/api/generate/jobs/<job_id>")
    def generate_job(job_id):
        job = jobs.get(job_id)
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
        details = [records.get(n, {"name": n}) for n in names]
        return jsonify(success=True, projects=names, details=details)

    @app.route("/api/projects/<name>")
    def load_project(name):
        safe = safe_project_name(name)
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
        safe = safe_project_name(name)
        data = deployer.build_zip(safe)
        return send_file(io.BytesIO(data), mimetype="application/zip", as_attachment=True,
                         download_name=f"{safe}.zip")

    @app.route("/api/projects/<name>/validate", methods=["POST"])
    def revalidate(name):
        safe = safe_project_name(name)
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
        return _copilot(copilot.modify, project_name_arg(data.get("projectName")), instruction, engine)

    @app.route("/api/add-feature-with-image", methods=["POST"])
    def add_feature_with_image():
        data = body()
        return _copilot(copilot.add_image, project_name_arg(data.get("projectName")),
                        data.get("featureDescription"), data.get("imageData"))

    # ------------------------------------------------------------ deployment
    def _deploy_error(exc: deployer.DeployError):
        return jsonify(success=False, error=str(exc)), exc.status

    @app.route("/api/deploy/prepare", methods=["POST"])
    def deploy_prepare():
        safe = project_name_arg(body().get("projectName"))
        try:
            target = deployer.prepare_deploy_target(safe)
        except deployer.DeployError as exc:
            return _deploy_error(exc)
        return jsonify(success=True, deployTarget=str(target), files=sorted(p.name for p in target.iterdir()))

    @app.route("/api/push-github", methods=["POST"])
    def push_github():
        data = body()
        safe = project_name_arg(data.get("projectName"))
        try:
            res = deployer.push_to_github(safe, data.get("githubUsername"), data.get("repoName"), data.get("token"),
                                          bool(data.get("private")))
        except deployer.DeployError as exc:
            return _deploy_error(exc)
        store.log_deployment({"project": safe, "provider": "github", "status": "pushed", "repo": res["repo"],
                              "url": res["repoUrl"]})
        return jsonify(success=True, repoNameSanitized=res["repo"].split("/", 1)[1], **res)

    @app.route("/api/deploy", methods=["POST"])
    def deploy():
        """Prepare deploy_target, optionally push to GitHub, then deploy on Render."""
        data = body()
        safe = project_name_arg(data.get("projectName") or (data.get("repo") or "").split("/")[-1])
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
            res = client.deploy_repo(repo.replace("/", "-"), f"https://github.com/{repo}")
            steps.append("Render deploy started")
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
        return jsonify(success=True, status="started", steps=steps, service_id=res["serviceId"],
                       deploy_id=res["deployId"], service_url=res["url"], dashboard=res.get("dashboard"), repo=repo)

    @app.route("/api/deploy-status")
    def deploy_status():
        service_id = request.args.get("service_id", "")
        deploy_id = request.args.get("deploy_id", "")
        project = request.args.get("project", "")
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
