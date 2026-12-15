"""User accounts for NovaForge itself (Firebase Authentication).

Firebase (free Spark plan) handles sign-up, sign-in with email/password or Google, password-reset and
verification emails. The browser sends its Firebase ID token with every API call; this module verifies it
against Google's public keys (only the Firebase project id is needed, no service-account secret) and keeps
a small local record per user: profile, which projects they own, and daily usage for fair-use limits.
"""

import json
import os
import threading
import time
from datetime import datetime, timezone
from typing import Dict, List, Optional

from config import Config
from db import Database


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def enabled() -> bool:
    return bool(Config.FIREBASE_PROJECT_ID and Config.FIREBASE_API_KEY)


def public_config() -> dict:
    """Values for the browser's Firebase SDK. Firebase web config is designed to be public."""
    return {
        "apiKey": Config.FIREBASE_API_KEY,
        "authDomain": Config.FIREBASE_AUTH_DOMAIN or f"{Config.FIREBASE_PROJECT_ID}.firebaseapp.com",
        "projectId": Config.FIREBASE_PROJECT_ID,
        "appId": Config.FIREBASE_APP_ID,
    }


# ---------------------------------------------------------------- token verification
class AuthError(Exception):
    def __init__(self, message, status=401):
        super().__init__(message)
        self.status = status


_token_cache: Dict[str, tuple] = {}  # token -> (claims, expires_at)
_cache_lock = threading.Lock()
_request = None


def _google_request():
    """google-auth transport with a small in-process cache of Google's public signing keys."""
    global _request
    if _request is None:
        import google.auth.transport.requests
        import requests

        class _Cached(requests.Session):
            _certs = {}

            def request(self, method, url, *a, **kw):  # noqa: D401
                hit = self._certs.get(url)
                if method.upper() == "GET" and hit and hit[1] > time.time():
                    return hit[0]
                resp = super().request(method, url, *a, **kw)
                if method.upper() == "GET" and resp.status_code == 200 and "securetoken" in url:
                    self._certs[url] = (resp, time.time() + 3600)
                return resp

        _request = google.auth.transport.requests.Request(session=_Cached())
    return _request


def verify_token(token: str) -> dict:
    """Return the Firebase user claims for a valid ID token, else raise AuthError."""
    if not token:
        raise AuthError("Please sign in to use NovaForge.")
    with _cache_lock:
        hit = _token_cache.get(token)
    if hit and hit[1] > time.time():
        return hit[0]
    try:
        from google.oauth2 import id_token
        claims = id_token.verify_firebase_token(token, _google_request(), audience=Config.FIREBASE_PROJECT_ID)
    except Exception:  # expired, wrong project, bad signature...
        raise AuthError("Your sign-in has expired or is invalid. Please sign in again.")
    if not claims or not claims.get("user_id") and not claims.get("sub"):
        raise AuthError("Invalid sign-in token.")
    user = {
        "uid": claims.get("user_id") or claims.get("sub"),
        "email": (claims.get("email") or "").lower(),
        "name": claims.get("name") or "",
        "picture": claims.get("picture") or "",
        "emailVerified": bool(claims.get("email_verified")),
        "provider": ((claims.get("firebase") or {}).get("sign_in_provider") or "password"),
    }
    with _cache_lock:
        if len(_token_cache) > 2000:
            _token_cache.clear()
        _token_cache[token] = (user, min(float(claims.get("exp", 0)), time.time() + 3000))
    return user


# ---------------------------------------------------------------- local account store
_ACCOUNT_TABLES = """
CREATE TABLE IF NOT EXISTS users (
    uid TEXT PRIMARY KEY, email TEXT, name TEXT, picture TEXT, provider TEXT,
    email_verified INTEGER DEFAULT 0, role TEXT DEFAULT 'user',
    created_at TEXT, last_login TEXT, settings TEXT DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS project_owners (
    project TEXT PRIMARY KEY, uid TEXT NOT NULL, created_at TEXT
);
CREATE INDEX IF NOT EXISTS project_owners_uid ON project_owners (uid);
CREATE TABLE IF NOT EXISTS user_secrets (
    uid TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL, updated_at TEXT,
    PRIMARY KEY (uid, kind)
);
CREATE TABLE IF NOT EXISTS usage (
    uid TEXT, day TEXT, kind TEXT, count INTEGER DEFAULT 0, PRIMARY KEY (uid, day, kind)
)
"""


class AccountStore:
    """Profiles, project ownership and daily usage. SQLite file locally; PostgreSQL when DATABASE_URL is set."""

    def __init__(self, path=None, url=None):
        sqlite_path = str(path or Config.ACCOUNTS_DB)
        self.db = Database(sqlite_path=sqlite_path, url=url if url is not None else ("" if path else None))
        if not self.db.pg:
            os.makedirs(os.path.dirname(sqlite_path) or ".", exist_ok=True)
        self._lock = self.db.lock
        self.db.script(_ACCOUNT_TABLES, _ACCOUNT_TABLES)

    def _conn(self):
        return self.db.connect()

    # encrypted per-user secrets (e.g. the user's own database link)
    def get_secret(self, uid: str, kind: str) -> Optional[str]:
        with self._conn() as c:
            row = c.execute("SELECT value FROM user_secrets WHERE uid = ? AND kind = ?", (uid, kind)).fetchone()
        return row["value"] if row else None

    def set_secret(self, uid: str, kind: str, value: str):
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO user_secrets (uid, kind, value, updated_at) VALUES (?,?,?,?) "
                      "ON CONFLICT (uid, kind) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                      (uid, kind, value, _now()))

    def delete_secret(self, uid: str, kind: str):
        with self._lock, self._conn() as c:
            c.execute("DELETE FROM user_secrets WHERE uid = ? AND kind = ?", (uid, kind))

    # users
    def touch_user(self, u: dict) -> dict:
        """Create or update the local profile for a signed-in Firebase user; returns the stored record."""
        with self._lock, self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE uid = ?", (u["uid"],)).fetchone()
            admins = {e.strip().lower() for e in Config.ADMIN_EMAILS if e.strip()}
            if row is None:
                first = c.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0
                role = "admin" if (u["email"] in admins or (first and not admins)) else "user"
                c.execute(
                    "INSERT INTO users (uid, email, name, picture, provider, email_verified, role, created_at, last_login)"
                    " VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT (uid) DO NOTHING",
                    (u["uid"], u["email"], u["name"], u["picture"], u["provider"], int(u["emailVerified"]), role,
                     _now(), _now()),
                )
            else:
                role = "admin" if u["email"] in admins else row["role"]
                c.execute(
                    "UPDATE users SET email=?, picture=COALESCE(NULLIF(?, ''), picture), provider=?, email_verified=?,"
                    " role=?, last_login=?, name=COALESCE(NULLIF(name, ''), ?) WHERE uid=?",
                    (u["email"], u["picture"], u["provider"], int(u["emailVerified"]), role, _now(), u["name"], u["uid"]),
                )
            return self._user(c.execute("SELECT * FROM users WHERE uid = ?", (u["uid"],)).fetchone())

    def get_user(self, uid: str) -> Optional[dict]:
        with self._conn() as c:
            row = c.execute("SELECT * FROM users WHERE uid = ?", (uid,)).fetchone()
        return self._user(row) if row else None

    def update_profile(self, uid: str, name: Optional[str] = None, settings: Optional[dict] = None) -> dict:
        with self._lock, self._conn() as c:
            if name is not None:
                c.execute("UPDATE users SET name = ? WHERE uid = ?", (name.strip()[:80], uid))
            if settings is not None:
                c.execute("UPDATE users SET settings = ? WHERE uid = ?", (json.dumps(settings)[:4000], uid))
            return self._user(c.execute("SELECT * FROM users WHERE uid = ?", (uid,)).fetchone())

    @staticmethod
    def _user(row) -> dict:
        d = dict(row)
        d["emailVerified"] = bool(d.pop("email_verified", 0))
        try:
            d["settings"] = json.loads(d.get("settings") or "{}")
        except ValueError:
            d["settings"] = {}
        return d

    # project ownership
    def owner(self, project: str) -> Optional[str]:
        with self._conn() as c:
            row = c.execute("SELECT uid FROM project_owners WHERE project = ?", (project,)).fetchone()
        return row["uid"] if row else None

    def set_owner(self, project: str, uid: str):
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO project_owners (project, uid, created_at) VALUES (?,?,?) "
                      "ON CONFLICT (project) DO UPDATE SET uid = excluded.uid", (project, uid, _now()))

    def projects_of(self, uid: str) -> List[str]:
        with self._conn() as c:
            return [r["project"] for r in c.execute("SELECT project FROM project_owners WHERE uid = ? ORDER BY created_at DESC", (uid,))]

    def owned_projects(self) -> Dict[str, str]:
        with self._conn() as c:
            return {r["project"]: r["uid"] for r in c.execute("SELECT project, uid FROM project_owners")}

    # usage limits
    def usage(self, uid: str, kind: str) -> int:
        with self._conn() as c:
            row = c.execute("SELECT count FROM usage WHERE uid=? AND day=? AND kind=?", (uid, _today(), kind)).fetchone()
        return row["count"] if row else 0

    def add_usage(self, uid: str, kind: str):
        with self._lock, self._conn() as c:
            c.execute("INSERT INTO usage (uid, day, kind, count) VALUES (?,?,?,1) "
                      "ON CONFLICT (uid, day, kind) DO UPDATE SET count = usage.count + 1", (uid, _today(), kind))
