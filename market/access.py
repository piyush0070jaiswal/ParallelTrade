"""Workspace access policies. Only the local operator can issue an owner invitation."""

import hashlib
import hmac
import secrets
import time


class Limited(ValueError):
    pass


SCHEMA = """
CREATE TABLE IF NOT EXISTS workspace(
    id INTEGER PRIMARY KEY CHECK(id=1), owner TEXT, invite TEXT, deadline INTEGER,
    registration INTEGER NOT NULL DEFAULT 1
);
INSERT INTO workspace(id) VALUES(1) ON CONFLICT(id) DO NOTHING;
CREATE TABLE IF NOT EXISTS access(
    name TEXT PRIMARY KEY, disabled INTEGER NOT NULL DEFAULT 0, last_login INTEGER
);
CREATE TABLE IF NOT EXISTS activity(
    id INTEGER PRIMARY KEY, stamp INTEGER, actor TEXT, event TEXT, target TEXT
);
CREATE INDEX IF NOT EXISTS user_sessions ON sessions(name);
"""


def fingerprint(value):
    return hashlib.sha256(value.encode()).hexdigest()


def derive(password, salt):
    if not isinstance(password, str) or not 10 <= len(password) <= 128:
        raise ValueError("Choose a password with 10–128 characters.")
    return hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)


def invite_owner(db):
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT owner FROM workspace").fetchone()[0]:
        raise ValueError("This workspace already has an owner.")
    code = secrets.token_urlsafe(32)
    db.execute("UPDATE workspace SET invite=?,deadline=?", (fingerprint(code), int(time.time()) + 86400))
    return code


def invite_active(db, code):
    owner, token, deadline = db.execute("SELECT owner,invite,deadline FROM workspace").fetchone()
    return (
        owner is None
        and token is not None
        and deadline is not None
        and deadline > time.time()
        and isinstance(code, str)
        and hmac.compare_digest(token, fingerprint(code))
    )


def valid_invite(db, code):
    if not invite_active(db, code):
        raise ValueError(
            "This owner link has expired or was already used. Sign in or issue a new link on the server."
        )


def log(db, actor, event, target=""):
    db.execute(
        "INSERT INTO activity(stamp,actor,event,target) VALUES(?,?,?,?)",
        (int(time.time()), actor, event, target),
    )
    db.execute("DELETE FROM activity WHERE id <= (SELECT MAX(id)-500 FROM activity)")


def status(db):
    owner, enabled = db.execute("SELECT owner,registration FROM workspace").fetchone()
    return owner, bool(enabled)


def admin(db, actor, action, p):
    owner, enabled = status(db)
    if not actor or actor != owner:
        raise PermissionError("Owner access required.")
    if action == "registration":
        enabled = p.get("enabled")
        if type(enabled) is not bool:
            raise ValueError("Select a registration policy.")
        db.execute("UPDATE workspace SET registration=?", (int(enabled),))
        log(db, actor, "Registration opened" if enabled else "Registration paused")
    elif action in ("suspend", "restore", "revoke"):
        name = p.get("target")
        if (
            not isinstance(name, str)
            or name == owner
            or not db.execute(
                "SELECT 1 FROM users WHERE name=? AND digest IS NOT NULL", (name,)
            ).fetchone()
        ):
            raise ValueError("Select a registered member other than yourself.")
        if action != "revoke":
            db.execute(
                """INSERT INTO access(name,disabled) VALUES(?,?)
                          ON CONFLICT(name) DO UPDATE SET disabled=excluded.disabled""",
                (name, int(action == "suspend")),
            )
        if action != "restore":
            db.execute("DELETE FROM sessions WHERE name=?", (name,))
        log(
            db,
            actor,
            {"suspend": "Suspended", "restore": "Restored", "revoke": "Signed out"}[action],
            name,
        )
    elif action != "admin":
        raise ValueError("Invalid admin action.")
    # No portfolio, alerts, session keys or password material in the admin response.
    users = [
        dict(name=name, disabled=bool(disabled), lastLogin=login, sessions=n, owner=name == owner)
        for name, disabled, login, n in db.execute("""
        SELECT u.name,a.disabled,a.last_login,COUNT(s.id)
        FROM users u LEFT JOIN access a ON a.name=u.name
        LEFT JOIN sessions s ON s.name=u.name
        WHERE u.digest IS NOT NULL GROUP BY u.name,a.disabled,a.last_login ORDER BY u.name""")
    ]
    events = [
        dict(stamp=stamp, actor=who, event=event, target=target)
        for stamp, who, event, target in db.execute(
            "SELECT stamp,actor,event,target FROM activity ORDER BY id DESC LIMIT 30"
        )
    ]
    return dict(users=users, events=events, registration=enabled)


def limit_attempts(db, user):
    db.execute("DELETE FROM failures WHERE stamp<?", (time.time() - 300,))
    if db.execute("SELECT COUNT(*) FROM failures WHERE name=?", (user,)).fetchone()[0] >= 6:
        raise Limited("Too many attempts. Try again in five minutes.")


def failed(db, user):
    db.execute("INSERT INTO failures VALUES (?,?)", (user, int(time.time())))
    db.commit()
    raise ValueError("Username unavailable or credentials incorrect.")


def change_password(db, user, p):
    limit_attempts(db, user)
    salt, expected = db.execute("SELECT salt,digest FROM users WHERE name=?", (user,)).fetchone()
    if not hmac.compare_digest(derive(p.get("current"), salt), expected):
        failed(db, user)
    if p["current"] == p.get("password"):
        raise ValueError("Choose a different password.")
    salt = secrets.token_bytes(16)
    db.execute(
        "UPDATE users SET salt=?,digest=? WHERE name=?", (salt, derive(p.get("password"), salt), user)
    )
    db.execute("DELETE FROM failures WHERE name=?", (user,))
    db.execute("DELETE FROM sessions WHERE name=?", (user,))
    db.execute("DELETE FROM codes WHERE name=?", (user,))
    log(db, user, "Changed password")
