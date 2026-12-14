"""AI automation engine (report section 3.3.3): Google Gemini via the google-genai SDK."""

import re
import threading
import time
from typing import List, Optional

from config import Config


class AIUnavailableError(RuntimeError):
    """Raised when no API key is configured or every model call failed."""


def clean_llm_output(text: str) -> str:
    """Strip markdown code fences and any chatter around the HTML document."""
    if not text:
        return ""
    text = text.strip()
    fence = re.search(r"```(?:html|HTML)?\s*\n(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()
    text = text.replace("```html", "").replace("```", "").strip()
    start = re.search(r"<!doctype html|<html", text, re.I)
    if start:
        text = text[start.start():]
    end = text.lower().rfind("</html>")
    if end != -1:
        text = text[: end + len("</html>")]
    return text.strip()


class GeminiEngine:
    def __init__(self, api_key: Optional[str] = None, models: Optional[List[str]] = None):
        self.api_key = api_key if api_key is not None else Config.GEMINI_API_KEY
        self.models = list(models or Config.GEMINI_MODELS)
        self._client = None
        self._working_model: Optional[str] = None
        self._lock = threading.Lock()

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def model_name(self) -> Optional[str]:
        return self._working_model or (self.models[0] if self.models else None)

    def _get_client(self):
        if not self.api_key:
            raise AIUnavailableError("GEMINI_API_KEY is not set in backend/.env")
        if self._client is None:
            with self._lock:
                if self._client is None:
                    try:
                        from google import genai  # imported lazily so tests run without the SDK
                    except ImportError as exc:
                        raise AIUnavailableError(
                            "The google-genai package could not be loaded in this Python environment "
                            f"({exc}). Reinstall the backend dependencies with "
                            "'pip install --force-reinstall -r requirements.txt' (Python 3.11+ recommended), "
                            "or use an OpenRouter key instead."
                        ) from exc
                    try:
                        self._client = genai.Client(api_key=self.api_key)
                    except ImportError as exc:
                        raise AIUnavailableError(
                            f"The Gemini SDK is missing a dependency in this Python environment ({exc}). "
                            "Start NovaForge with backend\\.venv (run start.ps1, or "
                            "'backend\\.venv\\Scripts\\python app.py'), or run 'pip install -r requirements.txt'."
                        ) from exc
        return self._client

    def _discover_model(self) -> Optional[str]:
        """Find an available Gemini 'flash' model that supports generateContent."""
        try:
            names = []
            for m in self._get_client().models.list():
                actions = getattr(m, "supported_actions", None) or []
                name = (getattr(m, "name", "") or "").replace("models/", "")
                if "generateContent" in actions and "gemini" in name:
                    names.append(name)
            # stable text models only: gemini-<version>-flash[-lite]; skip previews, image/tts, experiments
            stable = [n for n in names if re.fullmatch(r"gemini-\d+(\.\d+)?-flash(-lite)?", n)
                      and n not in self.models]
            def ver(n):
                return (float(re.search(r"\d+(\.\d+)?", n).group(0)), "lite" not in n)
            pool = sorted(stable, key=ver, reverse=True)
            return pool[0] if pool else None
        except Exception:
            return None

    def generate(self, prompt: str, system_instruction: Optional[str] = None, temperature: float = 0.7) -> str:
        """Send a prompt and return the raw text, trying each configured model in turn."""
        client = self._get_client()
        from google.genai import types

        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            max_output_tokens=32768,
            http_options=types.HttpOptions(timeout=Config.AI_TIMEOUT_SECONDS * 1000),
        )
        candidates = [self._working_model] if self._working_model else []
        candidates += [m for m in self.models if m not in candidates]
        errors = []
        tried_discovery = False
        i = 0
        while i < len(candidates):
            model = candidates[i]
            i += 1
            for attempt in range(3):
                try:
                    resp = client.models.generate_content(model=model, contents=prompt, config=config)
                    text = (getattr(resp, "text", None) or "").strip()
                    if not text:
                        raise AIUnavailableError("empty response")
                    self._working_model = model
                    return text
                except Exception as exc:  # network, quota, model-not-found ...
                    msg = str(exc)
                    errors.append(f"{model}: {msg[:200]}")
                    timed_out = "timed out" in msg.lower() or "timeout" in msg.lower()
                    transient = not timed_out and any(k in msg for k in ("503", "500", "UNAVAILABLE", "overloaded", "high demand"))
                    quota = "429" in msg or "RESOURCE_EXHAUSTED" in msg
                    if transient and attempt < 2:
                        time.sleep(3 if attempt == 0 else 8)  # busy model: back off, then try the next model
                        continue
                    if quota and attempt == 0 and "PerDay" not in msg and "per day" not in msg.lower():
                        time.sleep(20)  # free tier: per-minute limit, wait it out once
                        continue
                    break
                # a model that is "not found" for this key: discover what this key can use
            if not tried_discovery and errors and ("404" in errors[-1] or "NOT_FOUND" in errors[-1]):
                tried_discovery = True
                found = self._discover_model()
                if found and found not in candidates:
                    candidates.insert(i, found)
                continue
            if i == len(candidates) and not tried_discovery:
                tried_discovery = True
                found = self._discover_model()
                if found and found not in candidates:
                    candidates.append(found)
        raise AIUnavailableError("Gemini request failed: " + " | ".join(errors[-4:]))

    def test_connection(self) -> dict:
        started = time.time()
        try:
            text = self.generate("Reply with exactly the word: OK", temperature=0)
            return {
                "ok": True,
                "model": self._working_model,
                "reply": text[:40],
                "latencyMs": int((time.time() - started) * 1000),
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:500], "configured": self.configured}


# ---------------------------------------------------------------- OpenRouter
class OpenRouterEngine:
    """OpenRouter (OpenAI-compatible chat completions); gives access to Gemini, Claude, GPT, Llama, ..."""

    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, api_key: str = "", model: Optional[str] = None):
        self.api_key = (api_key or "").strip()
        self.models = [model or Config.OPENROUTER_MODEL]
        fb = Config.OPENROUTER_FALLBACK_MODEL
        if fb and fb not in self.models:
            self.models.append(fb)
        self._working_model: Optional[str] = None

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def model_name(self) -> Optional[str]:
        return self._working_model or self.models[0]

    def generate(self, prompt: str, system_instruction: Optional[str] = None, temperature: float = 0.7) -> str:
        if not self.api_key:
            raise AIUnavailableError("OpenRouter API key is not set")
        import requests

        messages = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})
        last = ""
        body = {"model": self.models[0], "messages": messages, "temperature": temperature, "max_tokens": 32000}
        if len(self.models) > 1:
            body["models"] = self.models  # OpenRouter falls through this list when a model fails
        for attempt in range(3):
            try:
                r = requests.post(
                    self.URL,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                             "X-Title": "NovaForge"},
                    json=body,
                    timeout=Config.AI_TIMEOUT_SECONDS,
                )
            except Exception as exc:
                last = str(exc)
                time.sleep(2)
                continue
            if r.status_code == 400 and "max_tokens" in body and "token" in r.text.lower():
                body.pop("max_tokens")  # some free models cap output lower; let the provider decide
                last = r.text[:200]
                continue
            if r.status_code in (429, 500, 502, 503) and attempt < 2:
                last = f"{r.status_code} {r.text[:200]}"
                time.sleep(3 * (attempt + 1))
                continue
            if not r.ok:
                raise AIUnavailableError(f"OpenRouter error {r.status_code}: {r.text[:300]}")
            data = r.json()
            try:
                text = (data["choices"][0]["message"]["content"] or "").strip()
            except (KeyError, IndexError, TypeError):
                raise AIUnavailableError(f"OpenRouter returned no content: {str(data)[:200]}")
            if not text:
                raise AIUnavailableError("OpenRouter returned an empty response")
            self._working_model = data.get("model") or self.models[0]
            return text
        raise AIUnavailableError("OpenRouter request failed: " + last[:300])

    def test_connection(self) -> dict:
        started = time.time()
        try:
            text = self.generate("Reply with exactly the word: OK", temperature=0)
            return {"ok": True, "model": self.model_name, "reply": text[:40],
                    "latencyMs": int((time.time() - started) * 1000)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:500], "configured": self.configured}


def detect_provider(api_key: str) -> str:
    key = (api_key or "").strip()
    if key.startswith("sk-or-"):
        return "openrouter"
    return "gemini"


class EngineManager:
    """The active AI engine. Can be switched at runtime from the UI (API key panel)."""

    def __init__(self, engine=None):
        if engine is not None:
            self.engine = engine
            self.provider = "custom"
        elif Config.AI_PROVIDER == "openrouter" or (not Config.GEMINI_API_KEY and Config.OPENROUTER_API_KEY):
            self.engine = OpenRouterEngine(Config.OPENROUTER_API_KEY, Config.OPENROUTER_MODEL)
            self.provider = "openrouter"
        else:
            self.engine = GeminiEngine()
            self.provider = "gemini"
        self._refresh_backup()

    def _refresh_backup(self):
        """With both keys configured, the other provider is a fallback when the active one is down."""
        self.backup = None
        if self.provider == "gemini" and Config.OPENROUTER_API_KEY:
            self.backup = OpenRouterEngine(Config.OPENROUTER_API_KEY, Config.OPENROUTER_MODEL)
        elif self.provider == "openrouter" and Config.GEMINI_API_KEY:
            self.backup = GeminiEngine(api_key=Config.GEMINI_API_KEY)

    def configure(self, provider: str, api_key: str, model: Optional[str] = None):
        provider = provider if provider in ("gemini", "openrouter") else detect_provider(api_key)
        if provider == "openrouter":
            engine = OpenRouterEngine(api_key, model or Config.OPENROUTER_MODEL)
        else:
            models = ([model] if model else []) + [m for m in Config.GEMINI_MODELS if m != model]
            engine = GeminiEngine(api_key=api_key, models=models)
        return provider, engine

    def activate(self, provider: str, engine):
        self.provider, self.engine = provider, engine
        self._refresh_backup()

    # delegate the engine interface
    @property
    def configured(self):
        return self.engine.configured

    @property
    def model_name(self):
        return self.engine.model_name

    def generate(self, *a, **kw):
        try:
            return self.engine.generate(*a, **kw)
        except AIUnavailableError as first:
            backup = getattr(self, "backup", None)
            if backup is None or not backup.configured:
                raise
            try:
                return backup.generate(*a, **kw)
            except AIUnavailableError as second:
                raise AIUnavailableError(f"{first} || backup provider: {second}") from second

    def test_connection(self):
        return self.engine.test_connection()

    def masked_key(self) -> str:
        key = getattr(self.engine, "api_key", "") or ""
        return (key[:4] + "…" + key[-4:]) if len(key) > 10 else ("set" if key else "")


def classify_ai_error(message: str, provider: str = "") -> dict:
    """Turn a raw provider error into a short, user-facing reason (shown in the builder UI)."""
    m = (message or "")
    low = m.lower()
    name = {"gemini": "Gemini", "openrouter": "OpenRouter"}.get((provider or "").lower(), "The AI provider")
    if "perday" in low or "per day" in low or "daily" in low:
        kind, title = "quota_daily", "Daily free-tier limit reached"
        text = (f"{name} says this API key has used up today's free requests. Builds use the offline studio engine "
                "until the quota resets (midnight Pacific time for Gemini), or add a second key (for example a free "
                "OpenRouter key) with the API Key button.")
    elif "429" in m or "resource_exhausted" in low or "quota" in low or "rate limit" in low or "rate-limit" in low:
        kind, title = "rate_limit", "API rate limit hit"
        text = (f"{name} rejected the request because the free-tier rate limit was exceeded (too many requests per "
                "minute). Wait a minute and generate again, or add a backup key with the API Key button.")
    elif "api key not valid" in low or "api_key_invalid" in low or "401" in m or "permission_denied" in low \
            or "403" in m or "unauthorized" in low:
        kind, title = "invalid_key", "API key rejected"
        text = f"{name} rejected the API key. Open API Key and paste a valid key."
    elif "503" in m or "unavailable" in low or "overloaded" in low or "high demand" in low or "502" in m:
        kind, title = "overloaded", "AI model overloaded"
        text = f"{name}'s models are overloaded right now (high demand). Try again in a few minutes."
    elif "timed out" in low or "timeout" in low or "deadline" in low:
        kind, title = "timeout", "AI request timed out"
        text = f"{name} took too long to answer. Try again; shorter descriptions also build faster."
    elif "no api key" in low or "not configured" in low or "no ai provider" in low:
        kind, title = "no_key", "No AI key configured"
        text = "Add a Gemini or OpenRouter key with the API Key button for AI-designed sites."
    elif "404" in m or "not_found" in low or "not found" in low:
        kind, title = "model_missing", "AI model not available"
        text = f"None of the configured {name} models is available for this key."
    elif "connection" in low or "network" in low or "name resolution" in low or "getaddrinfo" in low:
        kind, title = "network", "Can't reach the AI provider"
        text = f"NovaForge could not connect to {name}. Check the internet connection."
    else:
        kind, title = "error", "AI request failed"
        text = f"{name} returned an error."
    return {"kind": kind, "title": title, "message": text, "raw": m[:600]}
