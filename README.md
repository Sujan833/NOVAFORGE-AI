<p align="center"><img src="frontend/logo.png" alt="NovaForge logo" width="96"></p>

# NovaForge AI: Automated Web Application Builder using LLMs

**Live:** https://novaforge-dqa3.onrender.com · **Author:** [Sujan833](https://github.com/Sujan833) ·
**Contact:** sujanphani964@gmail.com

NovaForge turns a natural-language description into a complete, deployable web application.
It follows the pipeline described in the project report (`MAJOR PROJ DOC.pdf`):

```
Requirement acquisition
  -> 1. AI analysis & plan   the AI classifies the site archetype, infers user flows, designs sections,
                             its own palette/typography and writes all the copy (JSON brief)
  -> 2. AI generation        the AI writes the complete site from its brief + a 3-bullet architecture summary
  -> 3. AI self-review       the AI inspects its own code as design lead / QA and fixes what is missing
  -> 4. Validation & refine  structure, JS syntax and archetype checks (cart, filters, booking, pricing...)
                             go back to the AI until they pass; rule-based fixes for security and images
  -> Project files + Flask backend (orders, bookings, contact...) -> functional smoke test -> Deploy
```

The generator's instructions are the "autonomous Principal Full-Stack Architect" brief
(`SYSTEM_INSTRUCTION` in `backend/prompt_builder.py`). Photos come from a verified, labelled library of
Unsplash images (`image_library.py`) so they always load and match the content. If no AI is reachable,
an offline "studio" build (planner + renderer) keeps the builder usable, and the UI says so.

## Highlights

- **Thinks before it builds**: AI analysis → plan → generation → self-review → automatic refinement, with a
  live build log, background jobs that survive page reloads, and a clear banner showing which AI built the site
  (or why it fell back: rate limit, daily quota, invalid key, overload...).
- **Ticked features are real**: Authentication gives a sign-in / sign-up modal with sessions, Database gives a
  catalogue stored in the site's own SQLite database (pre-filled with the generated products and photos),
  Admin Dashboard gives stats, orders and add / edit / delete for the catalogue, plus Contact Form and File Upload.
- **Checks what you asked for**: explicit asks in the description (price filter, quick view, multi-step checkout,
  slide-out cart...) and every ticked feature are verified; anything missing goes back to the AI to fix.
- **Matching photos**: 160+ verified, labelled photos (food, fashion, beauty/salon, workspace, tech, travel...).
- **Preview**: sandboxed live preview where every link stays inside the site, plus Full screen
  (desktop / tablet / mobile), New tab and Reload.
- **Copilot**: targeted AI edits in seconds (the AI returns small edits instead of rewriting the page).
- **Ship it**: Push to GitHub with a GitHub sign-in or a token (creates the repo under that account) and one-click Render deploy
  with live status, a "Live" card with the URL, and automatic resume of suspended services.
- **Accounts (optional, free)**: sign in with email + password, Google or GitHub, forgot-password and verification
  emails, a profile page (name, photo, projects, live sites, today's usage). Each user only sees their own
  projects; daily fair-use limits per user; only admins change the server's AI keys.
- **Copilot undo**: every Copilot change keeps the previous version (last 20); "Undo last change" restores it.
- **Open to browse**: visitors land on the home page and docs without an account; NovaForge asks them to sign
  in only when they generate, edit, download, push, deploy or upload (what they typed stays on the page).
- **Live build progress**: 9 named stages (understanding, planning, writing, self-review, checks, database and
  API, saving, testing) with a timer, instead of a spinner.
- **Automatic model choice**: the best Gemini model that is available right now, with instant fallback when a
  model is busy, rate-limited, paid-only or slow (see *AI providers and fallbacks*).
- **Your own database**: each user can connect a free Neon PostgreSQL database in *Profile → My database*; their
  deployed sites then keep customers, orders and messages across restarts.
- **Clean interface**: black-and-white theme (dark and light) with green actions, one set of line icons, the
  Geist typeface and the NovaForge logo.

Every generated project contains:

```
backend/generated_projects/<Project-Name>/
    index.html  style.css  app.js        frontend
    server.py                            Flask backend (serves the frontend + REST API + SQLite)
    requirements.txt  render.yaml        deployment configuration
    README.md  novaforge.json            docs + validation report / metadata
```

## Project structure

```
frontend/                 NovaForge UI (served by the backend at http://localhost:5000)
backend/
  app.py                  Flask API (entry point)
  config.py               settings from backend/.env
  prompt_builder.py       requirement acquisition + prompt construction
  ai_engine.py            Google Gemini client (google-genai), model fallback and discovery
  validator.py            validation checks, metrics, rule-based corrections
  pipeline.py             generation -> validation -> iterative refinement -> files
  backend_generator.py    generated server.py (CRUD, auth, contact, upload, admin), render.yaml
  project_writer.py       project files + functional smoke test of the generated backend
  copilot.py              AI edits of an existing project, image insertion
  deployer.py             deploy_target preparation, zip, GitHub push, Render API
  storage.py              SQLite (default) or MongoDB Atlas storage
  metrics.py              functional accuracy, deployment success rate
  evaluate.py             benchmark evaluation (report chapter 7)
  site_planner.py         AI analysis/plan step (+ offline content plan used when no AI is reachable)
  site_renderer.py        offline "studio" renderer for the plan (safety net only)
  design_systems.py       fallback design tokens per vibe (the AI normally chooses its own)
  image_library.py        verified, labelled Unsplash photos the AI picks from
  template_engine.py      legacy offline generator (kept for compatibility)
  tests/                  pytest unit + integration tests
```

## Setup (Windows, PowerShell)

Requires Python 3.11+ and Git (Node.js optional: enables the JavaScript syntax check).

**Quick start:** run `.\start.ps1` (or double-click `start.bat`) in the project folder. It creates
`backend\.venv` on first run, installs the requirements and starts the server.

```powershell
cd backend
py -3.13 -m venv .venv         # Python 3.11+ needed (google-genai / pydantic)
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env      # then put your GEMINI_API_KEY in backend\.env
python app.py
```

`python app.py` always relaunches itself with `backend\.venv` when that folder exists, so starting it
from another environment (such as the old `backend\venv`, Python 3.10) still works. The old `venv`
folder is no longer used and can be deleted once nothing is running from it.

Open **http://localhost:5000**. The backend serves the UI, so no Live Server is needed. If you use VS Code
Live Server (port 5500), `.vscode/settings.json` tells it to ignore backend files so builds and deploys don't
reload the page (restart Live Server once after cloning).

**AI key from the UI:** click **API Key** in the top bar (or "Add Gemini / OpenRouter key" in the sidebar),
paste a Google Gemini key (`AIza…`) or an OpenRouter key (`sk-or-…`), optionally pick a model, and press
**Test & save**. The key is tested first; with "Remember" ticked it is written to `backend\.env`
(`GEMINI_API_KEY` or `OPENROUTER_API_KEY` + `AI_PROVIDER`). Saving keys from the UI is only allowed from
localhost, or with `NOVAFORGE_API_TOKEN` set.

Without a key the builder still works using the offline studio engine; the header badge
shows which engine is active. Click the badge to test the AI connection (`/api/test-ai`).

## Accounts: sign-in with email or Google (free, optional)

NovaForge uses **Firebase Authentication** (free Spark plan, no card, never sleeps) for its own users.
Without it, NovaForge runs as a single-user app on your computer, as before.

1. Open the [Firebase console](https://console.firebase.google.com), **Add project** (Analytics can be off).
2. **Build > Authentication > Get started > Sign-in method**: enable **Email/Password** and **Google**.
3. **Project settings > Your apps > Web (`</>`)**: register an app and copy `apiKey`, `authDomain`,
   `projectId`, `appId` (these are public by design; no service-account secret is needed).
4. **Authentication > Settings > Authorized domains**: make sure `localhost` and `127.0.0.1` are listed, and
   later add your live domain.
5. In NovaForge click **Set up sign-in** (top bar, shown on this computer only), paste the whole
   `firebaseConfig = {...}` block into the first field, add your admin email and press **Turn on sign-in**.
   Or put `FIREBASE_API_KEY`, `FIREBASE_AUTH_DOMAIN`, `FIREBASE_PROJECT_ID`, `FIREBASE_APP_ID` and
   `NOVAFORGE_ADMIN_EMAILS` in `backend\.env`.

**GitHub sign-in (optional)**: on GitHub open **Settings > Developer settings > OAuth Apps > New OAuth App**
(Homepage URL: your NovaForge address; Authorization callback URL: the one Firebase shows, which looks like
`https://<project-id>.firebaseapp.com/__/auth/handler`). Copy the Client ID and generate a Client secret, then in
Firebase **Authentication > Sign-in method > Add new provider > GitHub**, paste both and save.

What you get: sign-in / create account / forgot password / Google / GitHub, verification emails, a profile (avatar
button, top right) with display name, sign-in method, verified badge, your projects and live sites and today's
usage, change password and sign out. The server verifies every request's Firebase ID token against Google's
public keys, stores profiles and project ownership in `accounts.db`, keeps each user's projects private
(admins see all), stops two users' projects with the same name from overwriting each other (`Name-2`), and
applies `DAILY_BUILD_LIMIT` (15) and `DAILY_COPILOT_LIMIT` (60) per user per day. Email/password users must
verify their email before building (`REQUIRE_VERIFIED_EMAIL`).

## Hosting NovaForge itself (always on)

### Free, no credit card: Render + Neon + UptimeRobot (recommended)

Render's free web service has no card requirement but sleeps after ~15 idle minutes and wipes its disk on
restart. NovaForge handles that: with `NOVAFORGE_FILES_IN_DB=1` every project (files, Copilot history,
metadata) is also stored in PostgreSQL and restored on start, and a free uptime monitor keeps it awake.

1. **Database (Neon, free, no card)**: sign up at [neon.com](https://neon.com) with Google, create a project
   (region: AWS Asia Pacific / Singapore), and copy the **connection string**
   (`postgresql://...neon.tech/neondb?sslmode=require`).
2. **App (Render, free, no card)**: sign up at [render.com](https://render.com) with GitHub, then
   **New > Blueprint**, pick this repo. Render reads `render.yaml` and asks for the values: paste
   `DATABASE_URL` (from Neon), `GEMINI_API_KEY`, the four `FIREBASE_*` values, your email in
   `NOVAFORGE_ADMIN_EMAILS`, and `CORS_ORIGINS=https://<service-name>.onrender.com`. Click **Apply**;
   the first build takes a few minutes. `NOVAFORGE_SECRET_KEY` (encrypts users' database links) is generated
   by the Blueprint; on a service created by hand, add it under Environment with **Generate**, and never change
   it afterwards.
3. **Firebase**: Authentication > Settings > Authorized domains > add `<service-name>.onrender.com`.
4. **Keep it awake (UptimeRobot, free, no card)**: sign up at [uptimerobot.com](https://uptimerobot.com),
   **Add New Monitor > HTTP(s)**, URL `https://<service-name>.onrender.com/api/health`, interval 5 minutes.
   One always-on free service fits in Render's 750 free hours a month.

Notes: the server refuses to work until the Firebase values are set (so strangers can't use your Gemini key);
API keys typed in the UI are not kept on Render, so set them as environment variables in the Render
dashboard; Neon's free plan holds roughly 0.5-1 GB, which is hundreds of projects; a build that is running
while Render restarts is lost (start it again).

### Other options

Free web plans sleep when idle, and NovaForge needs a disk for projects. Options:

- **Free (recommended)**: an Oracle Cloud "Always Free" VM with PostgreSQL on the same disk. On the VM
  (Ubuntu 22.04/24.04) run one command:

  ```bash
  curl -fsSL https://raw.githubusercontent.com/Sujan833/NOVAFORGE-AI/main/deploy/oracle-install.sh | sudo bash -s -- your.domain.com
  ```

  It installs PostgreSQL, the app as a systemd service (gunicorn, restarts on crash and boot), Caddy with
  automatic HTTPS, opens ports 80/443 in the VM firewall and adds a daily database backup. Then:
  open TCP 80 and 443 in the Oracle console (VCN > Security List > Ingress rules), point your domain (a free
  DuckDNS name works) at the VM's IP, put `GEMINI_API_KEY` and the `FIREBASE_*` values in
  `/opt/novaforge/backend/.env`, add the domain to Firebase authorized domains and
  `sudo systemctl restart novaforge`. Until sign-in is set up the site is locked with an access token that
  the script prints. Run the same command again to update.
- **Docker** (any host): `docker build -t novaforge .` and
  `docker run -d --restart unless-stopped -p 80:8000 -v novaforge-data:/data --env-file backend/.env novaforge`.
- **Paid, simplest**: Railway Hobby or Render Starter with a disk mounted at `/data` and
  `NOVAFORGE_DATA_DIR=/data` (`render.yaml` and the `Dockerfile` are ready).

Always turn on accounts (above) before putting NovaForge on the internet; otherwise anyone with the URL can use
your AI key.

### Database

Locally NovaForge uses SQLite files (`novaforge.db`, `accounts.db`). Set
`DATABASE_URL=postgresql://user:password@host:5432/novaforge` and all of it (user profiles, project
ownership, daily usage, build history, deployments) is stored in PostgreSQL instead; the tables are created
automatically. Project files stay in `NOVAFORGE_DATA_DIR`; add `NOVAFORGE_FILES_IN_DB=1` to also keep them in
the database (for hosts whose disk is wiped on restart). On a server behind Caddy/nginx set
`NOVAFORGE_BEHIND_PROXY=1` (the install script does) so no visitor is treated as "this computer".

## Using the app

0. Open NovaForge: the home page explains the six-step workflow. Browsing needs no account; click **Sign in**
   (top right) or just start, and you are asked to sign in when you generate.
1. **Generate Your Project**: enter project name and description, pick the application type (Auto-detect,
   Restaurant/Café, Online Store, SaaS, Business & Services, Portfolio), generation mode (AI architect or
   instant studio build) and any extra features (Database, Authentication, Admin Dashboard, Contact Form,
   File Upload). Orders/bookings/checkout APIs are added automatically to match the site type. The AI's
   3-bullet architecture summary appears above the output. While it builds, the panel shows each stage live
   (an AI build takes about 2–6 minutes).
2. Review the **HTML / CSS / JavaScript / Backend** tabs, the live **Preview** and the **Validation** tab
   (validation score, HTML completeness, section integrity, component completeness, backend smoke tests).
3. **Copilot** applies targeted changes with the active AI (Gemini or OpenRouter); every change is re-validated.
4. **Download Project** gives a zip; run it with `pip install -r requirements.txt && python server.py`.
5. **Push to GitHub**: with sign-in on, click **Sign in with GitHub** (GitHub asks once for permission to create and
   update your repositories; no token to copy). Otherwise, or if you prefer, paste a personal access token with the
   `repo` scope. The repo is created under that GitHub account and remembered per project, then **Deploy** creates or redeploys a Render web
   service from that repo (resuming it if it was suspended) and shows progress until a green **Live** card with
   Open / Copy link / Render dashboard appears. Deploy state survives page reloads. Without GitHub/Render
   credentials, Deploy prepares `backend/deploy_target/` for manual deployment.
6. **Profile → My database**: paste a free Neon connection string once; later deploys store your sites' data there.
7. **Metrics** shows measured functional accuracy and deployment success rate.

## Your sites' data: each user's own database

Generated sites store customers, orders, bookings and messages in a database. By default that is a
SQLite file next to `server.py`, which Render's free plan wipes on every restart. To keep the data:

1. Create a free PostgreSQL database at [neon.tech](https://neon.tech) and copy its connection string.
2. In NovaForge open **Profile → My database**, paste it and click **Save & test**.
3. Deploy (or redeploy) a site. NovaForge sets the site's `DATABASE_URL` on Render, and every site gets its
   own schema in that database, so sites never mix data.

Security: the link is checked (public PostgreSQL host, standard port, SSL required), tested, stored
encrypted with `NOVAFORGE_SECRET_KEY` (set automatically by `render.yaml`), shown only as host/database
name, and never written into generated code or pushed to GitHub. Each user's link is used only for their
own sites.

## API

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/health` | server status, AI configured, storage |
| GET | `/api/test-ai` | test the active AI provider |
| GET/POST/DELETE | `/api/settings/ai` | view (masked), set `{apiKey, provider?, model?, remember?}` or remove the AI key |
| POST | `/api/generate` | `{projectName, projectType, description, backendFramework, features, mode}` (`techStack` still accepted) |
| POST | `/api/generate/start` | same body; starts a background build and returns `{jobId}` |
| GET | `/api/generate/jobs/<id>` | build status, live log, result or error (with `aiStatus`) |
| GET | `/api/projects` | list generated projects |
| GET | `/api/projects/<name>` | load code + validation report |
| GET | `/api/projects/<name>/download` | zip of the project |
| POST | `/api/projects/<name>/validate` | re-run validation and smoke tests |
| POST | `/api/copilot-modify` (alias `/api/add-feature`) | `{projectName, instruction}` |
| POST | `/api/add-feature-with-image` | `{projectName, featureDescription, imageData}` (data URL) |
| POST | `/api/push-github` | `{projectName, githubUsername, repoName, token}`; uses the token's account, creates the repo if needed |
| POST | `/api/deploy/prepare` | copy project into `deploy_target/` |
| POST | `/api/deploy` | `{projectName, repo?}` + header `X-Render-Api-Key` (or `RENDER_API_KEY`) |
| GET | `/api/deploy-status?service_id=&deploy_id=&project=` | Render deploy status (saved with the project) |
| GET/POST | `/api/auth/config` | public Firebase web config / one-time sign-in setup (this computer or admin) |
| GET/PUT | `/api/me` | signed-in user's profile and usage; update display name |
| GET/PUT/DELETE | `/api/me/database` | the user's own database for their sites: status (host only), save + test `{url}`, remove |
| GET | `/api/projects/<name>/history` | Copilot versions that can be restored |
| POST | `/api/projects/<name>/undo` | restore the version before the last Copilot change |
| GET | `/api/metrics` | functional accuracy, average validation metrics, deployment success rate |

## Tests and evaluation

```powershell
cd backend
.venv\Scripts\python -m pytest -q      # 79 tests (the PostgreSQL tests run on GitHub Actions)
python evaluate.py --limit 6      # generates benchmark apps and measures functional accuracy
```

`evaluate.py` writes `backend/evaluation/results-<time>.md/.json`. Accuracy is
`successful apps / generated apps x 100`, where an app succeeds only if it passes validation, its
frontend is served, its backend API passes the smoke tests, its structure is complete and its
`render.yaml` is valid.

## Security notes

- The server binds to `127.0.0.1` with debug off by default; CORS only allows localhost origins.
- With accounts on, every API call except health needs a valid Firebase ID token (`Authorization: Bearer`);
  the pages themselves are public, so visitors can read about NovaForge before signing in.
- Users' database links are checked (public PostgreSQL host, standard port, SSL), stored encrypted with
  `NOVAFORGE_SECRET_KEY`, shown only as host/database, and passed only to that user's own sites on Render.
  `NOVAFORGE_API_TOKEN` still works as an extra shared secret (`X-API-Key`).
- The preview iframe is sandboxed without `allow-same-origin`, so generated code cannot read the
  builder's storage. Render keys are kept for the browser tab only (sessionStorage); GitHub tokens are never written to `.git/config`.
- Generated backends hash passwords (werkzeug) and use parameterised SQL.

## Design decisions vs. the report

- **Database**: SQLite is the default (no setup, works offline, also used inside generated apps).
  MongoDB Atlas, described in the report as optional, is supported by setting `MONGODB_URI`.
- **Generated backend** is produced from tested building blocks rather than free-form LLM text, so every
  project starts; Gemini generates the frontend, which is validated and refined. Catalogue writes and order
  lists require a signed-in user when Authentication is selected.
- **Accuracy**: the 86% in the report is not hard-coded anywhere; run `evaluate.py` to measure it.
- PyTorch / Pandas / Matplotlib listed in the report's software requirements are not used by the system.

### AI providers and fallbacks

NovaForge chooses the Gemini model per task:

- **Heavy work** (planning, writing and reviewing the site, Copilot edits): `gemini-3.5-flash` first (the best
  model that is fast and reliable on the free tier when measured in December 2026), then `gemini-2.5-flash`,
  the newer `gemini-3.6-flash`, `gemini-3.8-flash`, `gemini-4-hydrogen` and `gemini-flash-latest`.
  Override with `GEMINI_MODEL`.
- **Light work** (connection test): `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` (override with
  `GEMINI_LIGHT_MODEL`).
- A model that fails is skipped for a while and the next one is used at once: busy (503) for 3 minutes,
  too slow or timed out for 15 minutes, per-minute limit for 1 minute, daily quota or paid-only (`limit: 0`)
  for 6 hours, not found for a day. When newer models free up they are used again automatically. If every
  listed model fails, NovaForge discovers any other available flash model. OpenRouter
falls back to the free `openrouter/free` router. With both `GEMINI_API_KEY` and `OPENROUTER_API_KEY` in
`backend\.env`, the other provider is used automatically when the active one is down.
