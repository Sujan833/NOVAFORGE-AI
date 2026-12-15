"""One small database layer for SQLite (local default) and PostgreSQL (servers, via DATABASE_URL).

Code writes SQL once with `?` placeholders; for PostgreSQL they become `%s`. Rows come back as dicts.
"""

import sqlite3
import threading
from contextlib import contextmanager

from config import Config


def is_postgres_url(url: str) -> bool:
    return (url or "").startswith(("postgres://", "postgresql://"))


class Database:
    def __init__(self, sqlite_path=None, url=None):
        self.url = url if url is not None else Config.DATABASE_URL
        self.pg = is_postgres_url(self.url)
        self.sqlite_path = str(sqlite_path or Config.SQLITE_PATH)
        self.lock = threading.Lock()
        if self.pg:
            import psycopg  # noqa: F401  (fail early with a clear error if the driver is missing)

    @property
    def kind(self):
        return "postgresql" if self.pg else "sqlite"

    @contextmanager
    def connect(self):
        if self.pg:
            # pooled: a remote database (Neon, ...) would otherwise pay a TLS handshake on every query
            from psycopg_pool import PoolTimeout
            try:
                with _pool(self.url).connection() as conn:  # commits on success, rolls back on error
                    yield _Conn(conn, True)
            except PoolTimeout as exc:
                raise RuntimeError("Could not connect to the database (DATABASE_URL) within 20 seconds. Check "
                                   "that the Neon/PostgreSQL database is running and the URL is right.") from exc
        else:
            conn = sqlite3.connect(self.sqlite_path, timeout=10)
            conn.row_factory = sqlite3.Row
            try:
                with conn:
                    yield _Conn(conn, False)
            finally:
                conn.close()

    def script(self, sqlite_sql: str, pg_sql: str):
        with self.connect() as c:
            c.script(pg_sql if self.pg else sqlite_sql)


_pools = {}
_pools_lock = threading.Lock()


def _pool(url):
    with _pools_lock:
        if url not in _pools:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
            _pools[url] = ConnectionPool(url, min_size=0, max_size=5, max_idle=240, timeout=20, open=True,
                                         check=ConnectionPool.check_connection,
                                         # prepare_threshold=None: no server-side prepared statements, which
                                         # connection poolers (Neon's "-pooler" URL, PgBouncer) can mix up
                                         kwargs={"row_factory": dict_row, "connect_timeout": 10,
                                                 "prepare_threshold": None, "keepalives": 1,
                                                 "keepalives_idle": 30})
        return _pools[url]


class _Conn:
    def __init__(self, raw, pg):
        self.raw, self.pg = raw, pg

    def _sql(self, sql):
        return sql.replace("?", "%s") if self.pg else sql

    def execute(self, sql, params=()):
        cur = self.raw.execute(self._sql(sql), tuple(params))
        return _Cursor(cur)

    def insert(self, sql, params=()) -> int:
        """INSERT and return the new row id (needs an `id` column)."""
        if self.pg:
            cur = self.raw.execute(self._sql(sql) + " RETURNING id", tuple(params))
            return cur.fetchone()["id"]
        return self.raw.execute(sql, tuple(params)).lastrowid

    def script(self, sql):
        if self.pg:
            for stmt in [s.strip() for s in sql.split(";") if s.strip()]:
                self.raw.execute(stmt)
        else:
            self.raw.executescript(sql)


class _Cursor:
    def __init__(self, cur):
        self.cur = cur

    def fetchone(self):
        row = self.cur.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(r) for r in self.cur.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())
