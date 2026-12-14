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
    # Preferred model first; the engine falls back through the list and, if
    # all fail with "not found", discovers an available flash model.
    GEMINI_MODELS = [
        m.strip()
        for m in (os.getenv("GEMINI_MODEL") or "gemini-2.5-flash,gemini-3.5-flash,gemini-flash-latest,gemini-3.5-flash-lite,gemini-3.1-flash-lite").split(",")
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
    GENERATED_ROOT = pathlib.Path(os.getenv("GENERATED_ROOT") or BASE_DIR / "generated_projects")
    DEPLOY_TARGET = pathlib.Path(os.getenv("DEPLOY_TARGET") or BASE_DIR / "deploy_target")
    FRONTEND_DIR = ROOT_DIR / "frontend"

    # --- Storage ---------------------------------------------------------
    # SQLite is the default. Set MONGODB_URI to use MongoDB Atlas instead.
    MONGODB_URI = (os.getenv("MONGODB_URI") or "").strip()
    MONGODB_DB = os.getenv("MONGODB_DB", "novaforge")
    SQLITE_PATH = pathlib.Path(os.getenv("SQLITE_PATH") or BASE_DIR / "novaforge.db")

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
    CORS_ORIGINS = [
        o.strip()
        for o in (
            os.getenv("CORS_ORIGINS")
            or "http://localhost:5000,http://127.0.0.1:5000,http://localhost:5500,http://127.0.0.1:5500"
        ).split(",")
        if o.strip()
    ]
    MAX_CONTENT_LENGTH = _int("MAX_CONTENT_LENGTH", 10 * 1024 * 1024)
