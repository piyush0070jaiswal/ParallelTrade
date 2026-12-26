"""Same-origin market API. Never place or forward a broker order."""

from . import access, contracts, storage, identity, feed
import hmac
import json
import re
import secrets
import threading
import time
from contextlib import closing
from http.cookies import SimpleCookie
from .collect import DATA, INDEX
from .research import backtest, catalog, integer, snapshot

TRADES = threading.BoundedSemaphore(2)
AUTH = threading.BoundedSemaphore(2)


def initial():
    return dict(watch=["RELIANCE", "TCS", "INFY", "HDFCBANK", "SBIN"], alerts={}, saved=[], books={})


def newbook():
    return dict(cash=10000000, positions={}, orders=[], step=0, version=0)


def connect():
    return storage.connect(DATA)


def login(db, action, p):
    user = str(p.get("name", "")).strip().casefold()
    password = p.get("password")
    if (
        user == "guest"
        or not re.fullmatch("[a-z0-9_]{3,32}", user)
        or not isinstance(password, str)
        or not 10 <= len(password) <= 128
    ):
        raise ValueError("Use 3–32 letters, numbers or underscores and a password of 10–128 characters.")
    if "invite" in p:
        access.valid_invite(db, p["invite"])
    elif action == "register" and not access.status(db)[1]:
        raise ValueError("New registrations are paused by the workspace owner.")
    access.limit_attempts(db, user)
    row = db.execute("SELECT salt,digest FROM users WHERE name=?", (user,)).fetchone()
    salt = row[0] if row else secrets.token_bytes(16)
    digest = access.derive(password, salt)
    if action == "login" and (not row or not hmac.compare_digest(digest, row[1])):
        access.failed(db, user)
    if identity.enabled() and ("invite" in p or user == access.status(db)[0]):
        identity.owner_factor(db, user, p)
    if action == "register" and not row:
        if identity.enabled():
            email = identity.verify(db, user, "register", p)
            if db.execute("SELECT 1 FROM mail WHERE email=?", (email,)).fetchone():
                raise ValueError("Account unavailable.")
            db.execute("INSERT INTO mail VALUES (?,?)", (user, email))
        db.execute("INSERT INTO users VALUES (?,?,?,?)", (user, salt, digest, json.dumps(initial())))
    elif action != "login":
        access.failed(db, user)
    if db.execute("SELECT 1 FROM access WHERE name=? AND disabled=1", (user,)).fetchone():
        raise PermissionError("This account is suspended. Contact the workspace owner.")
    db.execute("DELETE FROM failures WHERE name=?", (user,))
    db.execute(
        """INSERT INTO access(name,last_login) VALUES(?,?)
        ON CONFLICT(name) DO UPDATE SET last_login=excluded.last_login""",
        (user, int(time.time())),
    )
    if "invite" in p:
        # The caller holds an immediate transaction from validation through consumption.
        db.execute("UPDATE workspace SET owner=?,invite=NULL,deadline=NULL", (user,))
        db.execute("DELETE FROM sessions WHERE name=?", (user,))
        access.log(db, user, "Activated owner access")
    elif action == "register":
        access.log(db, user, "Created account")
    return user


def account(handler, action, p, live=None):
    cookie = SimpleCookie(handler.headers.get("Cookie", ""))
    sid = cookie["pt_session"].value if "pt_session" in cookie else ""

    digest = access.fingerprint

    expensive = action in ("login", "register", "password", "recover")
    if expensive and not AUTH.acquire(blocking=False):
        raise storage.Limited("Busy. Please try again.")
    try:
        with closing(connect()) as db, db:
            if action == "check_invite":
                # Checking the setup screen never consumes the link or authenticates anyone.
                return {"valid": access.invite_active(db, p.get("invite"))}
            db.execute("BEGIN IMMEDIATE")
            if action == "recover":
                return identity.recover(db, p)
            db.execute("DELETE FROM sessions WHERE expires<=?", (int(time.time()),))
            row = db.execute("SELECT name FROM sessions WHERE id=?", (digest(sid),)).fetchone()
            user = row[0] if row else None
            if action in ("admin", "suspend", "restore", "revoke", "registration"):
                return access.admin(db, user, action, p)
            if action in ("password", "signout_others"):
                if not user or user.startswith("@"):
                    raise PermissionError("Sign in with a registered account.")
                if action == "password":
                    access.change_password(db, user, p)
                else:
                    db.execute("DELETE FROM sessions WHERE name=? AND id<>?", (user, digest(sid)))
                    access.log(db, user, "Signed out other sessions")
            if action in ("login", "register", "logout", "guest", "password"):
                if action == "guest" and user:
                    raise ValueError("Sign out to start a guest session.")
                if action in ("login", "register"):
                    user = login(db, action, p)
                elif action == "logout":
                    user = None
                elif action == "guest":
                    user = "@" + secrets.token_hex(16)
                    db.execute(
                        "INSERT INTO users VALUES (?,?,?,?)", (user, None, None, json.dumps(initial()))
                    )
                db.execute("DELETE FROM sessions WHERE id=?", (digest(sid),))
                token = secrets.token_hex(32)
                ttl = 7 * 86400 if user else 0
                if user:
                    db.execute(
                        "INSERT INTO sessions VALUES (?,?,?)",
                        (digest(token), user, int(time.time()) + ttl),
                    )
                db.execute(
                    "DELETE FROM users WHERE name LIKE '@%' AND name NOT IN (SELECT name FROM sessions)"
                )
                secure = (
                    ""
                    if not identity.enabled()
                    and handler.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
                    else "; Secure"
                )
                handler.market_cookie = (
                    f"pt_session={token}; Max-Age={ttl}; HttpOnly; SameSite=Strict; Path=/{secure}"
                )
            owner, registration = access.status(db)
            if not user:
                if action not in ("me", "logout"):
                    raise ValueError("Sign in or start a guest session.")
                return dict(
                    verification=identity.enabled(),
                    name=None,
                    registration=registration,
                    owner=False,
                    sessions=0,
                    **initial(),
                )
            state = json.loads(db.execute("SELECT state FROM users WHERE name=?", (user,)).fetchone()[0])
            state["watch"] = [s for s in state["watch"] if s in snapshot()["members"]]
            state["alerts"] = {s: v for s, v in state["alerts"].items() if s in snapshot()["members"]}
            update(state, action, p, live)
            if action in {"watch", "alert", "order", "save", "forget", "advance", "reset"}:
                db.execute("UPDATE users SET state=? WHERE name=?", (json.dumps(state), user))
            count = db.execute("SELECT COUNT(*) FROM sessions WHERE name=?", (user,)).fetchone()[0]
            return dict(
                verification=identity.enabled(),
                name="Guest" if user.startswith("@") else user,
                owner=user == owner,
                registration=registration,
                sessions=count,
                **state,
            )
    finally:
        if expensive:
            AUTH.release()


def update(state, action, p, live=None):
    sym = p.get("symbol", "")
    d = snapshot()
    if action in ("watch", "alert", "order") and sym not in d["members"]:
        raise ValueError("Unknown stock.")
    if action == "watch":
        watch = state["watch"]
        if sym in watch:
            watch.remove(sym)
        else:
            watch.append(sym)
    elif action == "alert":
        price = integer(p, "target", 0, 10**9)
        if not price:
            state["alerts"].pop(sym, None)
        else:
            state["alerts"][sym] = [price, bool(p.get("above"))]
    elif action == "save":
        cfg = p["config"]
        state["saved"] = [cfg] + [x for x in state["saved"] if x != cfg][:11]
    elif action == "forget":
        i = integer(p, "index", 0, len(state["saved"]) - 1)
        state["saved"].pop(i)
    elif action in ("advance", "order", "reset"):
        mode = p.get("mode")
        if mode not in ("replay", "live"):
            raise ValueError("Unknown book.")
        book = state["books"].setdefault(mode, newbook())
        if mode == "replay" and action != "reset" and book.get("date", d["session"]) != d["session"]:
            raise ValueError("The replay day changed. Export your orders and reset the book.")
        if mode == "replay":
            book["date"] = d["session"]
        if p.get("version") != book["version"]:
            raise ValueError("Book changed. Reload before submitting again.")
        version = book["version"] + 1
        if action == "reset":
            book = state["books"][mode] = newbook()
            if mode == "replay":
                book["date"] = d["session"]
        elif action == "advance":
            if mode != "replay":
                raise ValueError("Only replay can advance.")
            book["step"] = min(374, book["step"] + integer(p, "step", 1, 375))
        else:
            if mode == "replay":
                if sym not in d["minutes"]:
                    raise ValueError("No complete session for this stock.")
                bar = d["minutes"][sym][book["step"]]
                stamp, price = bar[0], bar[4]
            else:
                if not live or live["symbol"] != sym or live["price"] != p.get("price"):
                    raise ValueError("Price changed. Refresh the quote before submitting.")
                stamp, price = live["stamp"], live["price"]
                # Recheck after waiting for the account transaction. Never fill a stale order.
                if feed.latest(sym)["price"] != price:
                    raise ValueError("The latest price changed. Check your order.")
            qty = integer(p, "qty", 1, 10000)
            side = p.get("side")
            pos = book["positions"]
            held = pos.get(sym, 0)
            if side == "Buy":
                if price * qty > book["cash"] or price * (qty + held) > 2500000:
                    raise ValueError("Insufficient funds or ₹25,000 per-stock limit exceeded.")
                sign = 1
            elif side == "Sell" and qty <= held:
                sign = -1
            else:
                raise ValueError("Cannot sell more shares than you hold.")
            book["cash"] -= sign * price * qty
            if held + sign * qty:
                pos[sym] = held + sign * qty
            else:
                pos.pop(sym, None)
            book["orders"].insert(0, [stamp, side, sym, qty, price, book["cash"]])
            if len(book["orders"]) > 1000:
                raise ValueError("Book has 1,000 trades. Export and reset before continuing.")
        book["version"] = version
    elif action not in ("login", "register", "guest", "me", "logout", "password", "signout_others"):
        raise ValueError("Unknown action.")


def dispatch(handler, action, p):
    contracts.validate(action, p)
    if action == "send_code":
        return identity.request_code(connect, p)
    if (
        action in ("bars", "quote", "order")
        and p["symbol"] not in snapshot()["members"]
        and not (action == "bars" and p["symbol"] == INDEX)
    ):
        raise ValueError("Unknown stock.")
    if action == "catalog":
        return catalog()
    if action == "pulse":
        return feed.read()
    if action == "bars":
        sym = p["symbol"]
        d = snapshot()
        return dict(daily=d["history"][sym], minutes=d["minutes"].get(sym, []))
    if action == "marks":
        step = integer(p, "step", 0, 374)
        return {s: rows[step][4] for s, rows in snapshot()["minutes"].items()}
    if action == "quote":
        return feed.latest(p["symbol"])
    if action in ("test", "save"):
        if not TRADES.acquire(blocking=False):
            raise ValueError("Two replays are running. Try again shortly.")
        try:
            result = backtest(p["config"])
            if action == "test":
                return result
        finally:
            TRADES.release()
    live = feed.latest(p["symbol"]) if action == "order" and p.get("mode") == "live" else None
    return account(handler, action, p, live)
