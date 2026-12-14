"""Persistent storage for project metadata, generation requests and deployments.

SQLite is the default (zero setup). If MONGODB_URI is set and pymongo is
installed, MongoDB Atlas is used instead, as described in report section 5.3.
Both stores expose the same small interface.
"""

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import List, Optional

from config import Config


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteStore:
    kind = "sqlite"

    def __init__(self, path=None):
        self.path = str(path or Config.SQLITE_PATH)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    name TEXT PRIMARY KEY,
                    display_name TEXT,
                    project_type TEXT,
                    description TEXT,
                    tech_stack TEXT,
                    backend_framework TEXT,
                    features TEXT,
                    engine TEXT,
                    validation TEXT,
                    created_at TEXT,
                    updated_at TEXT
                );
                CREATE TABLE IF NOT EXISTS generations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT,
                    request TEXT,
                    engine TEXT,
                    model TEXT,
                    iterations INTEGER,
                    validation_passed INTEGER,
                    metrics TEXT,
                    functional_ok INTEGER,
                    functional TEXT,
                    duration_ms INTEGER,
                    error TEXT,
                    created_at TEXT
                );
                CREATE TABLE IF NOT EXISTS deployments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project TEXT,
                    provider TEXT,
                    status TEXT,
                    url TEXT,
                    repo TEXT,
                    service_id TEXT,
                    deploy_id TEXT,
                    detail TEXT,
                    created_at TEXT,
                    updated_at TEXT
                );
                """
            )

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    # projects
    def upsert_project(self, rec: dict):
        with self._lock, self._conn() as c:
            existing = c.execute("SELECT created_at FROM projects WHERE name = ?", (rec["name"],)).fetchone()
            created = existing["created_at"] if existing else _now()
            c.execute(
                """INSERT OR REPLACE INTO projects
                (name, display_name, project_type, description, tech_stack, backend_framework, features,
                 engine, validation, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rec["name"], rec.get("display_name"), rec.get("project_type"), rec.get("description"),
                    json.dumps(rec.get("tech_stack") or []), rec.get("backend_framework"),
                    json.dumps(rec.get("features") or []), rec.get("engine"),
                    json.dumps(rec.get("validation") or {}), created, _now(),
                ),
            )

    def get_project(self, name: str) -> Optional[dict]:
        with self._conn() as c:
            row = c.execute("SELECT * FROM projects WHERE name = ?", (name,)).fetchone()
        return self._project(row) if row else None

    def list_projects(self) -> List[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        return [self._project(r) for r in rows]

    @staticmethod
    def _project(row) -> dict:
        d = dict(row)
        for k in ("tech_stack", "features", "validation"):
            try:
                d[k] = json.loads(d.get(k) or "null")
            except ValueError:
                pass
        return d

    # generations
    def log_generation(self, rec: dict) -> int:
        with self._lock, self._conn() as c:
            cur = c.execute(
                """INSERT INTO generations (project, request, engine, model, iterations, validation_passed,
                metrics, functional_ok, functional, duration_ms, error, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    rec.get("project"), json.dumps(rec.get("request") or {}), rec.get("engine"), rec.get("model"),
                    rec.get("iterations"), int(bool(rec.get("validation_passed"))),
                    json.dumps(rec.get("metrics") or {}), int(bool(rec.get("functional_ok"))),
                    json.dumps(rec.get("functional") or {}), rec.get("duration_ms"), rec.get("error"), _now(),
                ),
            )
            return cur.lastrowid

    def list_generations(self, limit: int = 500) -> List[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM generations ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in ("request", "metrics", "functional"):
                try:
                    d[k] = json.loads(d.get(k) or "null")
                except ValueError:
                    pass
            out.append(d)
        return out

    # deployments
    def log_deployment(self, rec: dict) -> int:
        with self._lock, self._conn() as c:
            cur = c.execute(
                """INSERT INTO deployments (project, provider, status, url, repo, service_id, deploy_id, detail,
                created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    rec.get("project"), rec.get("provider"), rec.get("status"), rec.get("url"), rec.get("repo"),
                    rec.get("service_id"), rec.get("deploy_id"), rec.get("detail"), _now(), _now(),
                ),
            )
            return cur.lastrowid

    def update_deployment_status(self, service_id: str, deploy_id: str, status: str, url: Optional[str] = None):
        with self._lock, self._conn() as c:
            c.execute(
                "UPDATE deployments SET status = ?, url = COALESCE(?, url), updated_at = ? WHERE service_id = ? AND deploy_id = ?",
                (status, url, _now(), service_id, deploy_id),
            )

    def list_deployments(self, limit: int = 500) -> List[dict]:
        with self._conn() as c:
            rows = c.execute("SELECT * FROM deployments ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]


class MongoStore:
    kind = "mongodb"

    def __init__(self, uri: str, db_name: str):
        from pymongo import MongoClient, DESCENDING  # optional dependency

        self._desc = DESCENDING
        self.client = MongoClient(uri, serverSelectionTimeoutMS=5000)
        self.client.admin.command("ping")
        self.db = self.client[db_name]
        self.db.projects.create_index("name", unique=True)

    def upsert_project(self, rec: dict):
        now = _now()
        doc = {k: v for k, v in rec.items()}
        doc["updated_at"] = now
        self.db.projects.update_one(
            {"name": rec["name"]}, {"$set": doc, "$setOnInsert": {"created_at": now}}, upsert=True
        )

    def get_project(self, name):
        return self.db.projects.find_one({"name": name}, {"_id": 0})

    def list_projects(self):
        return list(self.db.projects.find({}, {"_id": 0}).sort("updated_at", self._desc))

    def _insert(self, coll, rec):
        doc = dict(rec)
        doc["created_at"] = doc["updated_at"] = _now()
        doc["id"] = self.db[coll].count_documents({}) + 1
        self.db[coll].insert_one(doc)
        return doc["id"]

    def log_generation(self, rec):
        return self._insert("generations", rec)

    def list_generations(self, limit=500):
        return list(self.db.generations.find({}, {"_id": 0}).sort("id", self._desc).limit(limit))

    def log_deployment(self, rec):
        return self._insert("deployments", rec)

    def update_deployment_status(self, service_id, deploy_id, status, url=None):
        upd = {"status": status, "updated_at": _now()}
        if url:
            upd["url"] = url
        self.db.deployments.update_many({"service_id": service_id, "deploy_id": deploy_id}, {"$set": upd})

    def list_deployments(self, limit=500):
        return list(self.db.deployments.find({}, {"_id": 0}).sort("id", self._desc).limit(limit))


def create_store():
    if Config.MONGODB_URI:
        try:
            store = MongoStore(Config.MONGODB_URI, Config.MONGODB_DB)
            print("[storage] Using MongoDB")
            return store
        except Exception as exc:  # missing pymongo or unreachable cluster
            print(f"[storage] MongoDB unavailable ({str(exc)[:120]}); falling back to SQLite")
    return SQLiteStore()
