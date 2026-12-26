"""Encrypted online backups. Restore only into a new SQLite file or empty PostgreSQL database."""

import argparse
import os
import sqlite3
import subprocess
import tempfile
import time
from contextlib import closing
from pathlib import Path
from cryptography.fernet import Fernet, MultiFernet
from . import storage
from .collect import DATA

REVOKE = """
DELETE FROM sessions;
DELETE FROM users WHERE name LIKE '@%';
DELETE FROM codes;
UPDATE workspace SET invite=NULL,deadline=NULL;
DELETE FROM limits;
"""


def cipher():
    return MultiFernet([Fernet(k) for k in storage.secret("PT_BACKUP_KEYS", True).split()])


def pg(command, dsn, content=None):
    options = storage.pg_options(dsn)
    if not options.get("dbname"):
        raise ValueError("Use an explicit database name.")
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH")}
    for k, v in options.items():
        env["PG" + ("DATABASE" if k == "dbname" else k.upper())] = v
    return subprocess.run(
        command, env=env, input=content, capture_output=True, check=True, timeout=1200
    ).stdout


def backup(directory, data=DATA):
    key = cipher()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    dsn = storage.secret("PT_DATABASE_URL")
    if not dsn and not (data / "accounts.sqlite").is_file():
        raise ValueError("No SQLite source.")
    with closing(storage.connect(data)) as db:
        if dsn:
            payload = b"PG" + pg(
                ["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--no-password"], dsn
            )
        else:
            with closing(sqlite3.connect(":memory:")) as copy:
                db.backup(copy)
                if copy.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                    raise ValueError("Integrity check failed.")
                payload = b"SQ" + copy.serialize()
        encrypted = key.encrypt(payload)
        dest = directory / f"paralleltrade-{time.time_ns()}.ptbackup"
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(encrypted)
            tmp.flush()
            os.fsync(tmp.fileno())
        try:
            if key.decrypt(Path(tmp.name).read_bytes()) != payload:
                raise IOError("Backup verification failed.")
            os.replace(tmp.name, dest)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
        with db:
            db.execute(
                "INSERT INTO maintenance VALUES(1,?) ON CONFLICT(id) DO UPDATE SET backup=excluded.backup",
                (int(time.time()),),
            )
        return dest


def restore(source, destination=None):
    payload = cipher().decrypt(source.read_bytes())
    if payload[:2] == b"SQ" and destination:
        with closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(payload[2:])
            db.executescript(REVOKE)
            if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("Invalid database.")
            fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "wb") as out:
                out.write(db.serialize())
                out.flush()
                os.fsync(out.fileno())
    elif payload[:2] == b"PG" and not destination:
        import psycopg

        dsn = storage.secret("PT_RESTORE_URL", True)
        storage.pg_options(dsn)
        with psycopg.connect(dsn) as db:
            if db.execute(
                "SELECT 1 FROM pg_tables WHERE schemaname NOT IN ('pg_catalog','information_schema') LIMIT 1"
            ).fetchone():
                raise ValueError("Restore target must be empty.")
        # Use a separate, offline database until this transaction succeeds.
        sql = pg(["pg_restore", "--no-owner", "--no-acl", "--file=-"], dsn, payload[2:])
        pg(
            ["psql", "-X", "-w", "-q", "--single-transaction", "--set=ON_ERROR_STOP=1", "-f", "-"],
            dsn,
            sql + b"\nSET LOCAL search_path = public;\n" + REVOKE.encode(),
        )
    else:
        raise ValueError("Specify --sqlite-target only for SQLite archives.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["save", "restore", "schedule"])
    parser.add_argument("path", type=Path)
    parser.add_argument("--sqlite-target", type=Path)
    args = parser.parse_args()
    if args.command == "restore":
        restore(args.path, args.sqlite_target)
        return
    while True:
        print(backup(args.path), flush=True)
        if args.command == "save":
            break
        time.sleep(86400)


if __name__ == "__main__":
    main()
