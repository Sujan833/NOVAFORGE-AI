"""Central configuration for the NovaForge builder backend.

All settings come from environment variables (loaded from backend/.env).
Nothing secret is hard-coded here.
"""

import os
import pathlib

from dotenv import load_dotenv

BASE_DIR = pathlib.Path(__file__).resolve().parent
ROOT_DIR = BASE_DIR.parent
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


class Config:
    # --- AI engine -------------------------------------------------------
    GEMINI_API_KEY = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    # Models are tried in order; one that is busy, rate-limited, paid-only or missing is skipped for a
    # while and the next one is used, so a build never fails just because of the model choice.
    # "Heavy" work (planning, writing and reviewing the site, Copilot edits) prefers the strongest model that
    # is fast and reliable on the free tier (measured: 3.5 Flash), then newer models as fallbacks;
    # "light" work (connection tests, short answers) uses the fast lite models. GEMINI_MODEL overrides the heavy list.
    GEMINI_MODELS = [
        m.strip()
        for m in (os.getenv("GEMINI_MODEL") or
                  "gemini-3.5-flash,gemini-2.5-flash,gemini-3.6-flash,gemini-3.8-flash,gemini-4-hydrogen,gemini-flash-latest").split(",")
        if m.strip()
    ]
    GEMINI_LIGHT_MODELS = [
        m.strip()
        for m in (os.getenv("GEMINI_LIGHT_MODEL") or "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.5-flash,gemini-2.5-flash").split(",")
        if m.strip()
    ]
    OPENROUTER_API_KEY = (os.getenv("OPENROUTER_API_KEY") or "").strip()
    OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "google/gemini-2.5-flash")
    # Tried automatically when the chosen OpenRouter model fails (e.g. no credits): free models router.
    OPENROUTER_FALLBACK_MODEL = os.getenv("OPENROUTER_FALLBACK_MODEL", "openrouter/free")
    # "gemini" or "openrouter"; empty = Gemini if its key is set, else OpenRouter
    AI_PROVIDER = (os.getenv("AI_PROVIDER") or "").strip().lower()
    AI_TIMEOUT_SECONDS = _int("AI_TIMEOUT_SECONDS", 300)  # full-site generation can take a few minutes
    MAX_REFINEMENT_ITERATIONS = _int("MAX_REFINEMENT_ITERATIONS", 3)
    # Overall time budget for one AI build; review/refinement steps are skipped once it is used up.
    GENERATION_BUDGET_SECONDS = _int("GENERATION_BUDGET_SECONDS", 420)
    # When the AI is unavailable, generate with the deterministic template engine.
    ALLOW_TEMPLATE_FALLBACK = _bool("ALLOW_TEMPLATE_FALLBACK", True)

    # --- Paths -----------------------------------------------------------
    # NOVAFORGE_DATA_DIR moves all runtime data (projects, databases) to one folder, e.g. a mounted disk.
    DATA_DIR = pathlib.Path(os.getenv("NOVAFORGE_DATA_DIR") or BASE_DIR)
    GENERATED_ROOT = pathlib.Path(os.getenv("GENERATED_ROOT") or DATA_DIR / "generated_projects")
    DEPLOY_TARGET = pathlib.Path(os.getenv("DEPLOY_TARGET") or DATA_DIR / "deploy_target")
    FRONTEND_DIR = ROOT_DIR / "frontend"

    # --- Storage ---------------------------------------------------------
    # SQLite is the default. Set MONGODB_URI to use MongoDB Atlas instead.
    MONGODB_URI = (os.getenv("MONGODB_URI") or "").strip()
    MONGODB_DB = os.getenv("MONGODB_DB", "novaforge")
    # PostgreSQL for everything (profiles, ownership, usage, builds, deployments): postgresql://user:pass@host/db
    DATABASE_URL = (os.getenv("DATABASE_URL") or "").strip()
    # Also keep generated project files in that database (for hosts whose disk is wiped, e.g. Render free)
    FILES_IN_DB = _bool("NOVAFORGE_FILES_IN_DB", False)
    SQLITE_PATH = pathlib.Path(os.getenv("SQLITE_PATH") or DATA_DIR / "novaforge.db")
    ACCOUNTS_DB = pathlib.Path(os.getenv("ACCOUNTS_DB") or DATA_DIR / "accounts.db")

    # --- User accounts (Firebase Authentication, free Spark plan) --------
    # Leave empty to run without sign-in (single-user, local). These web config values are public by design.
    FIREBASE_API_KEY = (os.getenv("FIREBASE_API_KEY") or "").strip()
    FIREBASE_AUTH_DOMAIN = (os.getenv("FIREBASE_AUTH_DOMAIN") or "").strip()
    FIREBASE_PROJECT_ID = (os.getenv("FIREBASE_PROJECT_ID") or "").strip()
    FIREBASE_APP_ID = (os.getenv("FIREBASE_APP_ID") or "").strip()
    # Comma-separated admin emails; if empty, the first user who signs in becomes the admin.
    ADMIN_EMAILS = [e for e in (os.getenv("NOVAFORGE_ADMIN_EMAILS") or "").split(",") if e.strip()]
    # Fair-use limits per user per day (admins are not limited). 0 = unlimited.
    DAILY_BUILD_LIMIT = _int("DAILY_BUILD_LIMIT", 15)
    DAILY_COPILOT_LIMIT = _int("DAILY_COPILOT_LIMIT", 60)
    REQUIRE_VERIFIED_EMAIL = _bool("REQUIRE_VERIFIED_EMAIL", True)

    # --- Deployment ------------------------------------------------------
    RENDER_API_KEY = (os.getenv("RENDER_API_KEY") or "").strip()
    RENDER_REGION = os.getenv("RENDER_REGION", "oregon")
    RENDER_PLAN = os.getenv("RENDER_PLAN", "free")
    GITHUB_TOKEN = (os.getenv("GITHUB_TOKEN") or "").strip()
    GITHUB_USERNAME = (os.getenv("GITHUB_USERNAME") or "").strip()

    # --- Server / security ----------------------------------------------
    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = _int("PORT", 5000)
    DEBUG = _bool("FLASK_DEBUG", False)
    # Optional shared secret. When set, every /api call except health must
    # send it in the X-API-Key header.
    API_TOKEN = (os.getenv("NOVAFORGE_API_TOKEN") or "").strip()
    # Set on servers behind Caddy/nginx: nothing is treated as "this computer" (key and sign-in setup).
    BEHIND_PROXY = _bool("NOVAFORGE_BEHIND_PROXY", False)
    # Encrypts secrets users save (their database link). Any long random text; keep it the same across restarts.
    SECRET_KEY = (os.getenv("NOVAFORGE_SECRET_KEY") or "").strip()
    CORS_ORIGINS = [
        o.strip()
        for o in (
            os.getenv("CORS_ORIGINS")
            or "http://localhost:5000,http://127.0.0.1:5000,http://localhost:5500,http://127.0.0.1:5500"
        ).split(",")
        if o.strip()
    ]
    MAX_CONTENT_LENGTH = _int("MAX_CONTENT_LENGTH", 10 * 1024 * 1024)
