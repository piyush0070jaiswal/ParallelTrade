"""SQLite for local use. PostgreSQL is shared by production replicas."""

import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from contextlib import closing
from . import access


def secret(key, required=False):
    path = os.getenv(key + "_FILE")
    value = Path(path).read_text().strip() if path else os.getenv(key, "")
    if required and not value:
        raise RuntimeError("Missing " + key)
    return value


SCHEMA = (
    """
CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, digest BLOB, state TEXT);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, name TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS failures(name TEXT, stamp INTEGER);
CREATE INDEX IF NOT EXISTS expiry ON sessions(expires);
CREATE INDEX IF NOT EXISTS attempts ON failures(name,stamp);
CREATE TABLE IF NOT EXISTS mail(name TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS codes(name TEXT, purpose TEXT, email TEXT, digest TEXT, expires INTEGER, PRIMARY KEY(name,purpose));
CREATE TABLE IF NOT EXISTS used_otp(id INTEGER PRIMARY KEY, counter INTEGER);
CREATE TABLE IF NOT EXISTS limits(bucket TEXT PRIMARY KEY, period INTEGER, hits INTEGER);
CREATE TABLE IF NOT EXISTS maintenance(id INTEGER PRIMARY KEY, backup INTEGER);
"""
    + access.SCHEMA
)

POSTGRES_SCHEMA = (
    re.sub(r"(activity\(\s+id) INTEGER PRIMARY KEY", r"\1 BIGSERIAL PRIMARY KEY", SCHEMA)
    .replace(" BLOB", " BYTEA")
    .replace(" INTEGER", " BIGINT")
)


class Postgres:
    def __init__(self, dsn):
        import psycopg

        self.conn = psycopg.connect(
            dsn, connect_timeout=5, options="-c statement_timeout=10000 -c lock_timeout=6000"
        )
        self.commit = self.conn.commit
        self.close = self.conn.close

    def __enter__(self):
        return self

    def __exit__(self, t, v, tb):
        if t:
            self.conn.rollback()
        else:
            self.commit()

    def execute(self, sql, params=()):
        if sql == "BEGIN IMMEDIATE":
            # Serialize account state mutations across replicas, including owner activation.
            return self.conn.execute("SELECT pg_advisory_xact_lock(827625)")
        return self.conn.execute(sql.replace("?", "%s"), params) if params else self.conn.execute(sql)


_lock = threading.Lock()
_initialized = None


def pg_options(dsn):
    from psycopg.conninfo import conninfo_to_dict

    info = conninfo_to_dict(dsn)
    host = info.get("host", "")
    if (
        not (host.startswith("/") or host in ("localhost", "127.0.0.1", "::1"))
        and info.get("sslmode") != "verify-full"
    ):
        raise RuntimeError("Use sslmode=verify-full for remote PostgreSQL")
    return info


def connect(data):
    global _initialized
    dsn = secret("PT_DATABASE_URL")
    if not dsn:
        if os.getenv("PT_ORIGIN"):
            raise RuntimeError("Production requires PostgreSQL")
        db = sqlite3.connect(data / "accounts.sqlite", timeout=6)
        db.executescript(SCHEMA)
        return db
    pg_options(dsn)
    db = Postgres(dsn)
    with _lock:
        if _initialized != dsn:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    db.execute(POSTGRES_SCHEMA)
                _initialized = dsn
            except Exception:
                db.close()
                raise
    return db


Limited = access.Limited


def throttle(connect_fn, ip, action):
    now = int(time.time() // 60)
    groups = [("all", 180)]
    if action in ("login", "register", "recover", "guest", "check_invite", "password"):
        groups.append(("auth", 24))
    if action == "send_code":
        groups.append(("mail", 5))
    if action in ("simulate", "test", "save", "quote"):
        groups.append(("compute", 24))
    if action == "simulate":
        groups.append(("upload", 12))
    with closing(connect_fn()) as db, db:
        for key, maximum in groups:
            hits = db.execute(
                """INSERT INTO limits VALUES (?,?,1) ON CONFLICT(bucket) DO UPDATE SET
              hits=CASE WHEN limits.period=excluded.period THEN limits.hits+1 ELSE 1 END,
              period=excluded.period RETURNING hits""",
                (access.fingerprint(ip + ":" + key), now),
            ).fetchone()[0]
            if hits > maximum:
                raise Limited("Request limit reached. Wait one minute.")
            if hits == 1 and key == "all":
                db.execute("DELETE FROM limits WHERE period<?", (now - 2,))
                db.execute("DELETE FROM codes WHERE expires<=?", (int(time.time()),))
