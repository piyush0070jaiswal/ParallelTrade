"""Gunicorn entry point. Only a trusted HTTPS proxy should reach this listener."""

import base64
import csv
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import subprocess
import threading
import time
from contextlib import closing
from functools import lru_cache
from http import HTTPStatus
from types import SimpleNamespace
from urllib.parse import urlsplit
import pyotp
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST
import dashboard
from market import contracts, reference, service, storage, research, feed

REQUESTS = Counter("pt_requests", "Completed requests", ["status"])
LATENCY = Histogram("pt_latency_seconds", "Request duration by workload", ["workload"])
LAST = Gauge("pt_backup_timestamp_seconds", "Last verified backup")
CALENDAR = Gauge("pt_calendar_available", "Exchange session times confirmed")
QUOTES = Gauge("pt_current_quotes", "Fresh NSE quotes including index")
OPEN = Gauge("pt_market_open", "In an NSE trading session")
PENDING = Gauge("pt_close_pending", "Verified close behind the exchange calendar")
SLOTS = threading.BoundedSemaphore(1)


def configuration():
    origin = os.environ["PT_ORIGIN"]
    parsed = urlsplit(origin)
    if not parsed.hostname or parsed.username or origin != "https://" + parsed.netloc:
        raise RuntimeError("PT_ORIGIN must be an HTTPS origin without a path")
    for key in ("PT_DATABASE_URL", "PT_SMTP_PASSWORD", "PT_OWNER_TOTP", "PT_SECRET", "PT_METRICS_TOKEN"):
        if not os.getenv(key + "_FILE") or not storage.secret(key, True):
            raise RuntimeError("Mount " + key + " as a secret file.")
    for key in ("PT_SECRET", "PT_METRICS_TOKEN", "PT_OWNER_TOTP"):
        if len(storage.secret(key)) < 32:
            raise RuntimeError("Use at least 32 characters for " + key)
    pyotp.TOTP(storage.secret("PT_OWNER_TOTP")).now()
    for key in ("PT_SMTP_HOST", "PT_SMTP_USER", "PT_SMTP_FROM", "PT_CONTACT"):
        if not os.getenv(key):
            raise RuntimeError("Missing " + key)
    if os.getenv("UPSTOX_ACCESS_TOKEN") and not os.getenv("UPSTOX_ACCESS_TOKEN_FILE"):
        raise RuntimeError("Mount the optional broker token as a file.")
    if os.getenv("PT_DATA_RIGHTS") != "confirmed":
        raise RuntimeError("Review market-data rights before serving.")
    return origin, tuple(ipaddress.ip_network(v.strip()) for v in os.environ["PT_PROXIES"].split(","))


def ready():
    with closing(service.connect()) as db, db:
        db.execute("SELECT owner FROM workspace").fetchone()
    if not os.access(dashboard.executable(), os.X_OK) or not os.access(
        dashboard.BUILD / "research", os.X_OK
    ):
        raise RuntimeError("Engine unavailable")
    if not (
        research.catalog()["daily"]
        and research.snapshot()["minutes"]
        and (research.DATA / "snapshot.json").is_file()
    ):
        raise RuntimeError("Snapshot unavailable")
    for page in ("market.html", "index.html"):
        html(page)


@lru_cache(maxsize=2)
def html(page):
    content = (dashboard.ROOT / "viewer" / page).read_bytes()
    scripts = re.findall(rb"<script>(.*?)</script>", content, re.S)
    if not scripts:
        raise RuntimeError("Missing client scripts")
    hashes = " ".join(
        "'sha256-" + base64.b64encode(hashlib.sha256(s.replace(b"\r\n", b"\n")).digest()).decode() + "'"
        for s in scripts
    )
    return (
        content,
        "default-src 'none'; script-src "
        + hashes
        + "; style-src 'unsafe-inline'; img-src data:; font-src data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'",
    )


def lab_token():
    return hmac.digest(storage.secret("PT_SECRET", True).encode(), b"lab-v1", "sha256").hex()


def response(status, data, mime="application/json", extra=()):
    if not isinstance(data, bytes):
        data = json.dumps(data, allow_nan=False).encode()
    return status, data, [("Content-Type", mime), *extra]


def error(status, message):
    return response(status, {"error": message}, extra=[("Retry-After", "60")] if status == 429 else [])


def static(path):
    if path in ("/", "/index.html", "/lab", "/viewer.html"):
        lab = path in ("/lab", "/viewer.html")
        data, csp = html("index.html" if lab else "market.html")
        if lab:
            tag = f'<meta name="engine" content="{lab_token()}">'
            if path == "/lab":
                tag += '<meta name="real-session">'
            data = data.replace(b"<head>", b"<head>" + tag.encode(), 1)
        return response(200, data, "text/html; charset=utf-8", [("Content-Security-Policy", csp)])
    if path == "/policies":
        text = (
            (dashboard.ROOT / "docs/POLICIES.md")
            .read_text()
            .replace("{{contact}}", os.environ["PT_CONTACT"])
        )
        return response(200, text.encode(), "text/plain; charset=utf-8")
    if path == "/openapi.json":
        return response(200, reference.document())
    if path == "/sources.json":
        return response(200, research.snapshot()["sources"])
    if path == "/market.csv":
        return response(200, research.minute_csv(), "text/csv")
    if path in ("/template.csv", "/breakout-day.csv"):
        name = "two_symbols.csv" if path == "/template.csv" else "breakout-day.csv"
        return response(200, (dashboard.ROOT / "fixtures" / name).read_bytes(), "text/csv")
    return error(404, "Unknown resource.")


def route(env, origin, networks):
    path, method = env["PATH_INFO"], env["REQUEST_METHOD"]
    if method == "GET":
        if path == "/health/live":
            return response(200, {"live": True})
        if path == "/health/ready":
            ready()
            return response(200, {"ready": True})
        if path == "/metrics":
            if not hmac.compare_digest(
                env.get("HTTP_AUTHORIZATION", "").encode(),
                ("Bearer " + storage.secret("PT_METRICS_TOKEN", True)).encode(),
            ):
                return error(403, "Forbidden.")
            with closing(service.connect()) as db, db:
                LAST.set(db.execute("SELECT COALESCE(MAX(backup),0) FROM maintenance").fetchone()[0])
            pulse = feed.read()
            CALENDAR.set(int(pulse["phase"] != "unknown"))
            QUOTES.set(len(pulse["prices"]))
            OPEN.set(int(pulse["phase"] == "open"))
            PENDING.set(int(pulse["refresh"] in {"updating", "pending", "retry"}))
            return response(200, generate_latest(), CONTENT_TYPE_LATEST)
    remote = ipaddress.ip_address(env["REMOTE_ADDR"])
    if (
        not any(remote in net for net in networks)
        or env.get("HTTP_X_FORWARDED_PROTO") != "https"
        or env.get("HTTP_HOST") != origin[8:]
    ):
        return error(403, "Use the configured secure origin.")
    try:
        client = str(ipaddress.ip_address(env["HTTP_X_FORWARDED_FOR"].split(",")[-1].strip()))
    except (ValueError, KeyError):
        return error(403, "Missing client identity.")
    if method == "GET":
        if path in ("/market.csv", "/sources.json", "/openapi.json"):
            storage.throttle(service.connect, client, "download")
        return static(path)
    if method != "POST":
        return error(405, "Unsupported method.")
    lab = path == "/api/simulate"
    action = path.removeprefix("/api/market/")
    if not lab and (
        path != "/api/market/" + action or action not in contracts.ACTIONS or env.get("QUERY_STRING")
    ):
        return error(404, "Unknown API operation.")
    if (
        env.get("HTTP_ORIGIN") != origin
        or env.get("HTTP_SEC_FETCH_SITE", "same-origin") != "same-origin"
    ):
        return error(403, "Same-origin request required.")
    if (lab and env.get("HTTP_X_PARALLELTRADE") != lab_token()) or (
        not lab and env.get("HTTP_X_PT") != "research"
    ):
        return error(403, "Reload the dashboard.")
    if env.get("CONTENT_TYPE", "").partition(";")[0].lower() != (
        "text/csv" if lab else "application/json"
    ):
        return error(415, "Unsupported content type.")
    storage.throttle(service.connect, client, "simulate" if lab else action)
    size = env.get("CONTENT_LENGTH", "")
    if not re.fullmatch("[0-9]{1,9}", size) or not 0 < int(size) <= (
        dashboard.MAX_BYTES if lab else 8192
    ):
        return error(413, "Missing or excessive request size.")
    if lab and not SLOTS.acquire(blocking=False):
        return error(429, "Simulation busy.")
    try:
        payload = env["wsgi.input"].read(int(size))
        if len(payload) != int(size):
            return error(400, "Incomplete request.")
        if lab:
            params = dashboard.options(env.get("QUERY_STRING", ""))
            result = dashboard.simulate(payload, params)
            return response(
                200, result, "application/json" if params["mode"] == "batch" else "application/zip"
            )
        handler = SimpleNamespace(
            headers={"Host": env["HTTP_HOST"], "Cookie": env.get("HTTP_COOKIE", "")}, market_cookie=None
        )
        value = service.dispatch(handler, action, contracts.parse(payload))
        return response(
            200, value, extra=[("Set-Cookie", handler.market_cookie)] if handler.market_cookie else []
        )
    except storage.Limited:
        raise
    except PermissionError:
        return error(403, "Access denied.")
    except (csv.Error, ValueError) as exc:
        if lab or type(exc) is not ValueError:
            return error(422, "Check the request or CSV settings.")
        return error(422, str(exc)[:180])
    except subprocess.TimeoutExpired:
        return error(504, "Calculation timed out.")
    finally:
        if lab:
            SLOTS.release()


def create_app():
    origin, networks = configuration()

    def application(env, start_response):
        start = time.monotonic()
        request_id = secrets.token_hex(10)
        path = env["PATH_INFO"]
        workload = (
            "compute"
            if path in ("/api/simulate", "/api/market/test", "/api/market/save")
            else "api"
            if path.startswith("/api/")
            else "http"
        )
        event = {}
        try:
            status, data, headers = route(env, origin, networks)
        except storage.Limited:
            status, data, headers = error(429, "Too many requests. Wait one minute.")
        except Exception as exc:
            event["exception"] = type(exc).__name__
            status, data, headers = error(503, "Service temporarily unavailable.")
        elapsed = time.monotonic() - start
        REQUESTS.labels(str(status)).inc()
        LATENCY.labels(workload).observe(elapsed)
        if status >= 400 or not path.startswith(("/health/", "/metrics")):
            print(
                json.dumps(
                    dict(
                        timestamp=int(time.time()),
                        id=request_id,
                        status=status,
                        workload=workload,
                        ms=round(elapsed * 1000, 2),
                        **event,
                    )
                ),
                flush=True,
            )
        headers.extend(
            [
                ("X-Request-ID", request_id),
                ("Content-Length", str(len(data))),
                ("Cache-Control", "no-store"),
                ("Strict-Transport-Security", "max-age=31536000"),
                ("X-Frame-Options", "DENY"),
                ("X-Content-Type-Options", "nosniff"),
                ("Referrer-Policy", "no-referrer"),
                ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
            ]
        )
        start_response(f"{status} {HTTPStatus(status).phrase}", headers)
        return [data]

    return application
