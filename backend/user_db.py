"""Each user's own database for the sites they build ("My database" in the profile).

The user pastes a PostgreSQL connection link (for example a free Neon database). NovaForge
  * checks it points to a public PostgreSQL server (never this server's private network),
  * tests that it can connect,
  * stores it encrypted (Fernet, key from NOVAFORGE_SECRET_KEY) and only ever shows host + database name,
  * hands it to that user's deployed sites as their DATABASE_URL environment variable on Render.
It is never written into generated code, the project files or GitHub.
"""

import base64
import hashlib
import ipaddress
import socket
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from config import Config

ALLOWED_PORTS = {5432, 6543}


class UserDbError(ValueError):
    """A problem with the link; the message is safe to show to the user."""


def available() -> bool:
    return bool(Config.SECRET_KEY)


def _fernet():
    from cryptography.fernet import Fernet
    if not Config.SECRET_KEY:
        raise UserDbError("Saving databases is not set up on this server yet: the admin must add "
                          "NOVAFORGE_SECRET_KEY to the server's environment settings.")
    key = base64.urlsafe_b64encode(hashlib.sha256(Config.SECRET_KEY.encode()).digest())
    return Fernet(key)


def encrypt(url: str) -> str:
    return _fernet().encrypt(url.encode()).decode()


def decrypt(token: str) -> Optional[str]:
    from cryptography.fernet import InvalidToken
    try:
        return _fernet().decrypt(token.encode()).decode()
    except (InvalidToken, UserDbError, ValueError):
        return None


def _public_host(host: str) -> bool:
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise UserDbError(f"The database host '{host}' could not be found. Check the link.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if not ip.is_global:
            return False
    return True


def normalize(url: str) -> str:
    """Validate a pasted link; returns it with sslmode=require. Raises UserDbError."""
    url = (url or "").strip().strip('"').strip("'")
    if url.lower().startswith("psql "):
        url = url[5:].strip().strip("'\"")
    parts = urlsplit(url)
    if parts.scheme not in ("postgres", "postgresql"):
        raise UserDbError("Paste a PostgreSQL connection link. It starts with postgresql://")
    if not parts.hostname or not parts.username or not parts.password:
        raise UserDbError("The link needs a user, a password and a host, like "
                          "postgresql://user:password@host/dbname")
    port = parts.port or 5432
    if port not in ALLOWED_PORTS:
        raise UserDbError("Only the standard PostgreSQL ports (5432 or 6543) are allowed.")
    if not _public_host(parts.hostname):
        raise UserDbError("That database is on a private network address. Use a public database such as Neon.")
    query = dict(parse_qsl(parts.query))
    query["sslmode"] = "require"
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/postgres", urlencode(query), ""))


def describe(url: str) -> dict:
    p = urlsplit(url)
    host = p.hostname or ""
    short = host if len(host) <= 28 else host[:12] + "…" + host[-14:]
    return {"host": short, "database": (p.path or "/").lstrip("/") or "postgres"}


def test(url: str) -> dict:
    """Connect once and report the server version. Raises UserDbError with a readable reason."""
    import psycopg
    try:
        with psycopg.connect(url, connect_timeout=12, prepare_threshold=None, autocommit=True) as conn:
            version = conn.execute("SHOW server_version").fetchone()[0]
            conn.execute("CREATE SCHEMA IF NOT EXISTS novaforge_check")  # can the sites create their tables?
            conn.execute("DROP SCHEMA IF EXISTS novaforge_check")
    except psycopg.Error as exc:
        reason = " ".join(str(exc).split())
        p = urlsplit(url)
        if p.password:
            reason = reason.replace(p.password, "***")
        raise UserDbError("Could not use this database: " + reason[:240])
    return {"version": str(version).split(" ")[0]}
