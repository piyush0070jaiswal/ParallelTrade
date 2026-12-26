"""One authenticated Upstox V3 LTPC subscription for the workspace."""

import json
from concurrent.futures import ThreadPoolExecutor
import time
import uuid
from datetime import datetime, timedelta
from urllib.parse import quote, urlsplit
from urllib.request import Request
from . import research, schedule, storage
from .collect import API, DATA, INDEX, IST, candles, fetch, open_provider, paise

AUTH = "https://api.upstox.com/v3/feed/market-data-feed/authorize"


def token():
    try:
        return storage.secret("UPSTOX_ACCESS_TOKEN")
    except OSError:
        return ""


def authorize(secret):
    request = Request(AUTH, headers={"Accept": "application/json", "Authorization": "Bearer " + secret})
    with open_provider(request, timeout=8) as reply:
        value = json.load(reply)["data"]["authorized_redirect_uri"]
    url = urlsplit(value)
    if (
        url.scheme != "wss"
        or not (url.hostname or "").endswith(".upstox.com")
        or url.username
        or url.port not in (None, 443)
    ):
        raise ValueError("Invalid broker endpoint")
    return value


def subscribe(secret, keys):
    from websockets.sync.client import connect

    ws = connect(
        authorize(secret),
        open_timeout=8,
        close_timeout=2,
        ping_interval=15,
        ping_timeout=10,
        max_size=1024**2,
    )
    try:
        # Upstox requires the subscription request as a binary JSON frame.
        ws.send(
            json.dumps(
                dict(
                    guid=uuid.uuid4().hex,
                    method="sub",
                    data=dict(mode="ltpc", instrumentKeys=list(keys)),
                )
            ).encode()
        )
        return ws
    except Exception:
        ws.close()
        raise


def fresh(item, session, now):
    if session["phase"] != "open":
        return False
    stamp = datetime.fromisoformat(item["stamp"])
    return (
        datetime.fromisoformat(session["opens"])
        <= stamp
        <= now
        < datetime.fromisoformat(session["closes"])
        and 0 <= (now - stamp).total_seconds() <= (30 if item["broker"] else 150)
        and type(item["price"]) is int
        and 0 < item["price"] <= 10**9
    )


def decode(raw, keys, session, now):
    from .ticks_pb2 import FeedResponse

    out = {}
    for key, feed in FeedResponse.FromString(raw).feeds.items():
        if key not in keys or not feed.HasField("ltpc"):
            continue
        tick = feed.ltpc
        stamp = datetime.fromtimestamp(tick.ltt / 1000, IST)
        item = dict(
            symbol=keys[key],
            price=paise(tick.ltp),
            stamp=stamp.isoformat(timespec="milliseconds"),
            broker=True,
        )
        if tick.cp > 0:
            item["previous"] = paise(tick.cp)
        if fresh(item, session, now):
            out[keys[key]] = item
    return out


def minute(key, symbol, session, now):
    rows = candles(fetch(API + "intraday/" + quote(key, safe="") + "/minutes/1"), True)
    for bar in reversed(rows):
        start = datetime.fromisoformat(bar[0]).replace(tzinfo=IST)
        stamp = start + timedelta(minutes=1)
        if stamp > now:
            continue
        item = dict(symbol=symbol, price=bar[4], stamp=stamp.isoformat(), broker=False)
        if start >= datetime.fromisoformat(session["opens"]) and fresh(item, session, now):
            return item
        break
    return None


def read(now=None):
    now = now or datetime.now(IST)
    session = schedule.state(schedule.read_json(DATA / "calendar.json"), now)
    info = schedule.read_json(DATA / "refresh.json")
    data = research.snapshot()
    day = data["history"][INDEX][-1][0]
    status = "current" if day == session["target"] else "pending" if session["target"] else "unknown"
    if status == "pending" and info.get("target") == session["target"]:
        status = info["status"]
    result = dict(
        **session,
        revision=data["revision"],
        end=day,
        refresh=status,
        prices={},
        source="none",
        asof=now.isoformat(timespec="seconds"),
    )
    if session["phase"] != "open":
        return result
    saved = schedule.read_json(DATA / "prices.json")
    if (
        saved.get("revision") != data["revision"]
        or not 0 <= now.timestamp() - saved.get("time", 0) <= 35
    ):
        return result
    result["source"] = saved["source"]
    result["prices"] = {s: q for s, q in saved["prices"].items() if fresh(q, session, now)}
    return result


def latest(sym):
    info = read()
    if info["phase"] != "open":
        raise ValueError("NSE is closed or trading hours are unconfirmed.")
    if sym not in info["prices"]:
        raise ValueError("No fresh price. Paper orders paused for this stock.")
    return info["prices"][sym]


class Quotes:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="candles")
        self.jobs = {}
        self.ws = None
        self.secret = ""
        self.retry = 0
        self.delay = 5
        self.idle = 0
        self.last_write = 0
        self.last_minute = 0
        self.cursor = 0
        self.version = None
        self.prices = {}

    def cancel_jobs(self):
        for job in self.jobs:
            job.cancel()
        self.jobs.clear()

    def disconnect(self):
        self.cancel_jobs()
        ws, self.ws = self.ws, None
        if ws:
            try:
                ws.close()
            except OSError:
                pass
        self.prices.clear()
        self.last_write = 0

    def step(self, now, session, data):
        if session["phase"] != "open":
            self.disconnect()
            return 5
        keys = {v["key"]: s for s, v in data["members"].items()} | {"NSE_INDEX|Nifty 50": INDEX}
        secret = token()
        if self.version != data["revision"] or secret != self.secret:
            self.disconnect()
            self.version, self.secret = data["revision"], secret
            self.retry, self.delay = 0, 5
        clock = time.monotonic()
        if secret and not self.ws and clock >= self.retry:
            try:
                self.ws = subscribe(secret, keys)
                self.cancel_jobs()
                self.last_write = 0
                self.prices.clear()
                self.idle = clock
            except Exception as error:
                self.retry = clock + self.delay
                self.delay = min(300, self.delay * 2)
                # Never log credentials, signed websocket URLs or response bodies.
                print("Market stream unavailable:", type(error).__name__, flush=True)
        if self.ws:
            try:
                try:
                    raw = self.ws.recv(timeout=1)
                except TimeoutError:
                    raw = None
                if raw is not None:
                    ticks = decode(raw, keys, session, datetime.now(IST))
                    for symbol, tick in ticks.items():
                        if tick["stamp"] > self.prices.get(symbol, {}).get("stamp", ""):
                            self.prices[symbol] = tick
                            self.idle = clock
                            self.delay = 5
                if clock - self.idle > 35:
                    raise TimeoutError("No recent trades")
            except Exception as error:
                self.disconnect()
                self.retry = clock + self.delay
                self.delay = min(300, self.delay * 2)
                print("Market stream interrupted:", type(error).__name__, flush=True)
        else:
            for job in list(self.jobs):
                if job.done():
                    symbol = self.jobs.pop(job)
                    try:
                        item = job.result()
                        if item and fresh(item, session, now):
                            self.prices[symbol] = item
                    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError):
                        pass
            # Stagger the public requests. Never queue an unbounded backlog on slow networks.
            if clock >= self.last_minute + 1.1 and len(self.jobs) < 3:
                self.last_minute = clock
                key = list(keys)[self.cursor % len(keys)]
                self.cursor += 1
                self.jobs[self.pool.submit(minute, key, keys[key], session, now)] = keys[key]
        if clock - self.last_write >= 1:
            self.last_write = clock
            self.prices = {s: q for s, q in self.prices.items() if fresh(q, session, datetime.now(IST))}
            schedule.write_json(
                DATA / "prices.json",
                dict(
                    revision=self.version,
                    time=datetime.now(IST).timestamp(),
                    prices=self.prices,
                    source="websocket" if self.ws else "minute",
                ),
            )
        return 0 if self.ws else 0.2

    def run(self, stop):
        try:
            while not stop.is_set():
                try:
                    now = datetime.now(IST)
                    session = schedule.state(schedule.read_json(DATA / "calendar.json"), now)
                    wait = self.step(now, session, research.snapshot())
                except Exception as error:
                    print("Quote worker retry:", type(error).__name__, flush=True)
                    self.disconnect()
                    wait = 5
                stop.wait(wait)
        finally:
            self.disconnect()
            self.pool.shutdown(wait=False, cancel_futures=True)
