"""One small database layer for SQLite (local default) and PostgreSQL (servers, via DATABASE_URL).

Code writes SQL once with `?` placeholders; for PostgreSQL they become `%s`. Rows come back as dicts.
"""

import sqlite3
import threading
import time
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
            conn = _pg_connect(self.url)
            try:
                with conn.transaction():  # commits on success, rolls back on error
                    yield _Conn(conn, True)
            finally:
                conn.close()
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


class DatabaseUnavailable(RuntimeError):
    """The PostgreSQL server could not be reached. The message is safe to show to users."""


def _pg_connect(url):
    """A fresh connection for each unit of work, retried while a serverless database (Neon) wakes up.

    No connection pool on purpose: a pool kept handing out connections that the database had already
    dropped (Neon suspends idle computes) and then timed out, which broke builds and Push to GitHub.
    """
    import psycopg
    from psycopg.rows import dict_row
    last = None
    for attempt in range(3):
        try:
            # prepare_threshold=None: no server-side prepared statements (Neon "-pooler" / PgBouncer safe)
            return psycopg.connect(url, row_factory=dict_row, connect_timeout=10, prepare_threshold=None,
                                   autocommit=True, keepalives=1, keepalives_idle=30)
        except psycopg.OperationalError as exc:
            last = exc
            time.sleep(1 + attempt * 2)
    reason = " ".join(str(last).split())[:200]
    raise DatabaseUnavailable("The database is not reachable right now. Please try again in a minute. "
                              f"(PostgreSQL: {reason})") from last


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
