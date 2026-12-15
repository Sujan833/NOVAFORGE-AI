"""Keeps generated project files in the database too, for hosts whose disk is wiped on restart
(Render free plan). Turned on by NOVAFORGE_FILES_IN_DB=1 together with DATABASE_URL.

Every time a project is written (build, Copilot change, undo, metadata), its folder is copied into the
`project_files` table; when the server starts, projects missing on disk are restored from it.
"""

import pathlib
import threading
from datetime import datetime, timezone

from config import Config
from db import Database

SKIP_DIRS = {"uploads", "__pycache__", ".git"}
SKIP_FILES = {"database.db", "database.db-journal"}
MAX_FILE_BYTES = 2 * 1024 * 1024

_db = None
_lock = threading.Lock()


def enabled() -> bool:
    return bool(Config.FILES_IN_DB and Config.DATABASE_URL)


def _database() -> Database:
    global _db
    with _lock:
        if _db is None or _db.url != Config.DATABASE_URL:
            _db = Database(url=Config.DATABASE_URL)
            blob = "BYTEA" if _db.pg else "BLOB"
            ddl = (f"CREATE TABLE IF NOT EXISTS project_files (project TEXT NOT NULL, path TEXT NOT NULL, "
                   f"content {blob}, updated_at TEXT, PRIMARY KEY (project, path))")
            _db.script(ddl, ddl)
        return _db


def _files(pdir: pathlib.Path):
    for p in sorted(pdir.rglob("*")):
        rel = p.relative_to(pdir)
        if not p.is_file() or any(part in SKIP_DIRS for part in rel.parts) or p.name in SKIP_FILES:
            continue
        if p.stat().st_size > MAX_FILE_BYTES:
            continue
        yield rel.as_posix(), p.read_bytes()


def sync_project(safe_name: str, pdir: pathlib.Path):
    """Mirror one project folder into the database (adds, updates and removes rows)."""
    if not enabled() or not pdir.exists():
        return
    db = _database()
    now = datetime.now(timezone.utc).isoformat()
    files = dict(_files(pdir))
    with db.lock, db.connect() as c:
        stored = {r["path"] for r in c.execute("SELECT path FROM project_files WHERE project = ?", (safe_name,))}
        for path in stored - set(files):
            c.execute("DELETE FROM project_files WHERE project = ? AND path = ?", (safe_name, path))
        for path, data in files.items():
            c.execute("INSERT INTO project_files (project, path, content, updated_at) VALUES (?,?,?,?) "
                      "ON CONFLICT (project, path) DO UPDATE SET content = excluded.content, "
                      "updated_at = excluded.updated_at", (safe_name, path, data, now))


def restore_all(root: pathlib.Path) -> int:
    """Write back every stored project that is missing on disk. Returns how many were restored."""
    if not enabled():
        return 0
    db = _database()
    root = root.resolve()
    restored = set()
    with db.connect() as c:
        rows = c.execute("SELECT project, path, content FROM project_files ORDER BY project").fetchall()
    for r in rows:
        pdir = (root / r["project"]).resolve()
        if root not in pdir.parents:
            continue
        if (pdir / "index.html").exists() and r["project"] not in restored:
            continue  # already on disk
        target = (pdir / r["path"]).resolve()
        if pdir not in target.parents:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(bytes(r["content"] or b""))
        restored.add(r["project"])
    return len(restored)
