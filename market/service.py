"""Same-origin market API. Never place or forward a broker order."""

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from contextlib import closing
from datetime import datetime, timedelta
from http.cookies import SimpleCookie
from urllib.parse import quote
from urllib.request import Request, urlopen
from .collect import API, DATA, IST, candles, fetch, paise
from .research import backtest, catalog, integer, snapshot

LOCK = threading.Lock()
TRADES = threading.BoundedSemaphore(2)
AUTH = threading.BoundedSemaphore(2)
CACHE = {}


def latest(sym):
    """Upstox broker quotes if configured, otherwise the latest completed intraday bar."""
    key = snapshot()["members"][sym]["key"]
    token = os.getenv("UPSTOX_ACCESS_TOKEN")
    with LOCK:
        now = datetime.now(IST)
        prev = CACHE.get(sym)
        if (
            prev
            and time.monotonic() - prev[0] < 12
            and now.strftime("%H:%M") < "15:30"
            and (now - datetime.fromisoformat(prev[1]["stamp"])).total_seconds() <= 150
        ):
            return prev[1]
        try:
            if token:
                req = Request(
                    "https://api.upstox.com/v2/market-quote/quotes?instrument_key="
                    + quote(key, safe=""),
                    headers={"Authorization": "Bearer " + token, "Accept": "application/json"},
                )
                with urlopen(req, timeout=6) as response:
                    row = next(iter(json.load(response)["data"].values()))
                stamp = datetime.fromtimestamp(int(row["last_trade_time"]) / 1000, IST)
                price = paise(row["last_price"])
            else:
                rows = candles(fetch(API + "intraday/" + quote(key, safe="") + "/minutes/1"), True)
                completed = [b for b in rows if b[0] < now.isoformat(timespec="minutes")[:16]]
                stamp = datetime.fromisoformat(completed[-1][0]).replace(tzinfo=IST) + timedelta(
                    minutes=1
                )
                price = completed[-1][4]
        except (OSError, KeyError, ValueError, IndexError, StopIteration, TypeError, OverflowError):
            raise ValueError(
                "No current Upstox quote. Market closed or feed unavailable. Replay remains available."
            ) from None
        now = datetime.now(IST)
        if not (
            0 < price <= 10**9
            and stamp.date() == now.date()
            and "09:15" <= now.strftime("%H:%M") < "15:30"
            and 0 <= (now - stamp).total_seconds() <= 150
        ):
            raise ValueError("Market closed or quote too old. Live paper orders paused.")
        result = dict(symbol=sym, price=price, stamp=stamp.isoformat(), broker=bool(token))
        CACHE[sym] = (time.monotonic(), result)
        return result


def initial():
    return dict(watch=["RELIANCE", "TCS", "INFY", "HDFCBANK", "SBIN"], alerts={}, saved=[], books={})


def newbook():
    return dict(cash=10000000, positions={}, orders=[], step=0, version=0)


def connect():
    db = sqlite3.connect(DATA / "accounts.sqlite", timeout=6)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(name TEXT PRIMARY KEY, salt BLOB, digest BLOB, state TEXT);
    CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, name TEXT, expires INTEGER);
    CREATE TABLE IF NOT EXISTS failures(name TEXT, stamp INTEGER);
    """)
    return db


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
    db.execute("DELETE FROM failures WHERE stamp<?", (time.time() - 300,))
    if db.execute("SELECT COUNT(*) FROM failures WHERE name=?", (user,)).fetchone()[0] >= 6:
        raise ValueError("Too many attempts. Try again in five minutes.")
    row = db.execute("SELECT salt,digest FROM users WHERE name=?", (user,)).fetchone()
    salt = row[0] if row else secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2)
    if action == "register" and not row:
        db.execute("INSERT INTO users VALUES (?,?,?,?)", (user, salt, digest, json.dumps(initial())))
    elif action != "login" or not row or not hmac.compare_digest(digest, row[1]):
        db.execute("INSERT INTO failures VALUES (?,?)", (user, time.time()))
        db.commit()
        raise ValueError("Username unavailable or credentials incorrect.")
    db.execute("DELETE FROM failures WHERE name=?", (user,))
    return user


def account(handler, action, p, live=None):
    cookie = SimpleCookie(handler.headers.get("Cookie", ""))
    sid = cookie["pt_session"].value if "pt_session" in cookie else ""

    def digest(s):
        return hashlib.sha256(s.encode()).hexdigest()

    if not AUTH.acquire(blocking=False):
        raise ValueError("Busy. Please try again.")
    try:
        with closing(connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
            row = db.execute("SELECT name FROM sessions WHERE id=?", (digest(sid),)).fetchone()
            user = row[0] if row else None
            if action in ("login", "register", "logout", "guest"):
                if action == "guest" and user:
                    raise ValueError("Sign out to start a guest session.")
                user = (
                    login(db, action, p)
                    if action in ("login", "register")
                    else "@" + secrets.token_hex(16)
                    if action == "guest"
                    else None
                )
                if action == "guest":
                    db.execute(
                        "INSERT INTO users VALUES (?,?,?,?)", (user, None, None, json.dumps(initial()))
                    )
                db.execute("DELETE FROM sessions WHERE id=?", (digest(sid),))
                db.execute(
                    "DELETE FROM users WHERE name LIKE '@%' AND name NOT IN (SELECT name FROM sessions)"
                )
                token = secrets.token_hex(32)
                ttl = 7 * 86400 if user else 0
                if user:
                    db.execute(
                        "INSERT INTO sessions VALUES (?,?,?)", (digest(token), user, time.time() + ttl)
                    )
                secure = (
                    ""
                    if handler.headers.get("Host", "").split(":")[0] in ("127.0.0.1", "localhost")
                    else "; Secure"
                )
                handler.market_cookie = (
                    f"pt_session={token}; Max-Age={ttl}; HttpOnly; SameSite=Strict; Path=/{secure}"
                )
            if not user:
                if action not in ("me", "logout"):
                    raise ValueError("Sign in or start a guest session.")
                return dict(name=None, **initial())
            state = json.loads(db.execute("SELECT state FROM users WHERE name=?", (user,)).fetchone()[0])
            state["watch"] = [s for s in state["watch"] if s in snapshot()["members"]]
            state["alerts"] = {s: v for s, v in state["alerts"].items() if s in snapshot()["members"]}
            update(state, action, p, live)
            db.execute("UPDATE users SET state=? WHERE name=?", (json.dumps(state), user))
            return dict(name="Guest" if user.startswith("@") else user, **state)
    finally:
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
                now = datetime.now(IST)
                if not (
                    "09:15" <= now.strftime("%H:%M") < "15:30"
                    and 0 <= (now - datetime.fromisoformat(stamp)).total_seconds() <= 150
                ):
                    raise ValueError("Expired quote.")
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
    elif action not in ("login", "register", "guest", "me", "logout"):
        raise ValueError("Unknown action.")


def dispatch(handler, action, p):
    if action == "catalog":
        return catalog() | {"broker": bool(os.getenv("UPSTOX_ACCESS_TOKEN"))}
    if action == "bars":
        sym = p["symbol"]
        d = snapshot()
        return dict(daily=d["history"][sym], minutes=d["minutes"].get(sym, []))
    if action == "marks":
        step = integer(p, "step", 0, 374)
        return {s: rows[step][4] for s, rows in snapshot()["minutes"].items()}
    if action == "quote":
        return latest(p["symbol"])
    if action in ("test", "save"):
        if not TRADES.acquire(blocking=False):
            raise ValueError("Two replays are running. Try again shortly.")
        try:
            result = backtest(p["config"])
            if action == "test":
                return result
        finally:
            TRADES.release()
    live = latest(p["symbol"]) if action == "order" and p.get("mode") == "live" else None
    return account(handler, action, p, live)
