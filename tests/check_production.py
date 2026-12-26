"""Offline release checks. PT_TEST_DSN must point at a disposable local PostgreSQL cluster."""

import io
import json
import os
import secrets
import shutil
import sqlite3
import ssl
import subprocess
import sys
import tempfile
import threading
from contextlib import closing, contextmanager
from pathlib import Path
from unittest.mock import patch
from wsgiref.simple_server import make_server
import psycopg
import pyotp
from psycopg.conninfo import make_conninfo
from cryptography.fernet import Fernet, InvalidToken
from playwright.sync_api import sync_playwright, expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import production
from market import access, backup, identity, service, storage, reference, contracts


@contextmanager
def databases():
    dsn = os.environ["PT_TEST_DSN"]
    with psycopg.connect(dsn, autocommit=True) as db:
        if db.info.host not in ("127.0.0.1", "localhost", "::1") and not db.info.host.startswith("/"):
            raise RuntimeError("Use a disposable local cluster")
        names = ["pttest_" + secrets.token_hex(8) for _ in range(2)]
        created = []
        try:
            for name in names:
                db.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name)))
                created.append(name)
            yield [make_conninfo(dsn, dbname=name) for name in names]
        finally:
            for name in created:
                db.execute(psycopg.sql.SQL("DROP DATABASE {}").format(psycopg.sql.Identifier(name)))


def rejected(kind, task):
    try:
        task()
    except kind:
        return
    raise AssertionError("Expected " + str(kind))


def local_backup(root):
    key = Fernet.generate_key().decode()
    os.environ["PT_BACKUP_KEYS"] = key
    with closing(storage.connect(root)) as db, db:
        db.execute("INSERT INTO users VALUES('member',NULL,NULL,'{}')")
        db.execute("INSERT INTO sessions VALUES('a','member',1234)")
        db.execute("UPDATE workspace SET invite='test'")
    archive = backup.backup(root, root)
    target = root / "recovered.sqlite"
    os.environ["PT_BACKUP_KEYS"] = Fernet.generate_key().decode()
    rejected(InvalidToken, lambda: backup.restore(archive, target))
    os.environ["PT_BACKUP_KEYS"] += " " + key
    backup.restore(archive, target)
    rejected(FileExistsError, lambda: backup.restore(archive, target))
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("SELECT name FROM users").fetchall() == [("member",)]
        assert not db.execute("SELECT * FROM sessions").fetchall()
        assert db.execute("SELECT invite FROM workspace").fetchone() == (None,)
    archive.write_bytes(archive.read_bytes()[:-4])
    rejected(InvalidToken, lambda: backup.restore(archive, target))
    print("SQLite recovery, key rotation, tamper detection and overwrite guard passed")


def configure(root, origin, source, destination):
    os.environ.update(
        PT_ORIGIN=origin,
        PT_DATA_RIGHTS="confirmed",
        PT_SMTP_FROM="test@example.org",
        PT_SMTP_HOST="smtp.invalid",
        PT_SMTP_USER="test",
        PT_CONTACT="test@example.org",
        PT_PROXIES="127.0.0.1/32",
        PT_RESTORE_URL=destination,
    )
    for key, value in dict(
        PT_DATABASE_URL=source,
        PT_SECRET=secrets.token_hex(32),
        PT_METRICS_TOKEN=secrets.token_hex(32),
        PT_SMTP_PASSWORD=secrets.token_hex(32),
        PT_OWNER_TOTP=pyotp.random_base32(),
    ).items():
        path = root / key
        path.write_text(value)
        os.environ[key + "_FILE"] = str(path)
    with patch.dict(os.environ, PT_DATA_RIGHTS="pending"):
        rejected(RuntimeError, production.create_app)
    with patch.dict(os.environ, PT_SECRET_FILE=""):
        rejected(RuntimeError, production.create_app)


def checks(root, app, origin, mail):
    def call(action, status=200, body=None, session="", **headers):
        raw = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
        get = action.startswith("/")
        env = dict(
            PATH_INFO=action if get else "/api/market/" + action,
            REQUEST_METHOD="GET" if get else "POST",
            REMOTE_ADDR="127.0.0.1",
            HTTP_HOST=origin[8:],
            HTTP_X_FORWARDED_PROTO="https",
            HTTP_X_FORWARDED_FOR="127.0.0.2",
            HTTP_ORIGIN=origin,
            HTTP_X_PT="research",
            HTTP_COOKIE=session,
            CONTENT_LENGTH=str(len(raw)),
            CONTENT_TYPE="application/json",
        )
        env["wsgi.input"] = io.BytesIO(raw)
        response = []
        data = b"".join(app(env | headers, lambda s, h: response.extend([int(s.split()[0]), dict(h)])))
        assert response[0] == status, (
            action,
            response[0],
            data[:150] if response[0] != 200 else "unexpected success",
        )
        assert "Strict-Transport-Security" in response[1]
        if status == 429:
            assert response[1]["Retry-After"] == "60"
        return (data if get else json.loads(data)), response[1].get("Set-Cookie", "")

    call("/health/live")
    call("/health/ready")
    call("/metrics", 403)
    assert (
        b"pt_requests_total"
        in call("/metrics", HTTP_AUTHORIZATION="Bearer " + storage.secret("PT_METRICS_TOKEN"))[0]
    )
    assert b"test@example.org" in call("/policies")[0]
    assert json.loads(call("/openapi.json")[0]) == reference.document()
    call("me", 403, HTTP_ORIGIN="https://example.net")
    call("me", 403, HTTP_X_FORWARDED_PROTO="http")
    call("me", 403, REMOTE_ADDR="192.0.2.1")
    call("me", 413, b"x" * 8193)
    call("me", 415, CONTENT_TYPE="text/html")
    call("me", 422, b'{"k":1,"k":2}')
    call("me", 422, {"admin": True})
    call("alert", 422, dict(target=100, symbol="TCS", above="yes"))
    call("order", 422, dict(version=False, symbol="TCS", qty=1, side="Buy", mode="replay"))
    call("test", 422, dict(config={"start": "2024-01-01", "end": "2024-05-01", "fee": False}))
    call("admin", 403)
    with patch.object(service, "dispatch", side_effect=RuntimeError("private details")):
        assert "private" not in call("me", 503)[0]["error"]
    with closing(service.connect()) as db, db:
        invite = access.invite_owner(db)
    password = secrets.token_hex(16)
    user = {"name": "operator", "email": "operator@example.org", "invite": invite}
    call("send_code", body=user | {"purpose": "register"})
    form = user | {"password": password, "code": mail[-1]}
    call("register", 422, form)
    otp = pyotp.TOTP(storage.secret("PT_OWNER_TOTP")).now()
    result, cookie = call("register", body=form | {"otp": otp})
    assert result["owner"] and all(k in cookie for k in ("Secure", "HttpOnly", "SameSite=Strict"))
    sid = cookie.split(";")[0]
    call("admin", session=sid)
    call("login", 422, dict(name="operator", password=password, otp=otp))
    call("send_code", body=dict(name="operator", purpose="recover"))
    reset = dict(name="operator", password=secrets.token_hex(16), code=mail[-1])
    call("recover", body=reset)
    call("recover", 422, reset)
    call("admin", 403, session=sid)
    call("login", 422, dict(name="operator", password=reset["password"]))
    # Simulate two replicas using one shared limiter.
    other = production.create_app()
    with patch.object(storage.time, "time", return_value=1800000000):
        for _ in range(24):
            storage.throttle(service.connect, "127.0.0.6", "login")
        app = other
        call("login", 429, HTTP_X_FORWARDED_FOR="127.0.0.6")
    print(
        "HTTPS policy, validation, owner MFA, email verification, recovery, revocation and shared throttling passed"
    )


def browser(root, app, origin, server, mail):
    key = root / "key.pem"
    cert = root / "cert.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-x509",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-keyout",
            key,
            "-out",
            cert,
        ],
        check=True,
        capture_output=True,
    )
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(cert, key)
    server.socket = tls.wrap_socket(server.socket, server_side=True)

    def proxy(env, send):
        env.update(HTTP_X_FORWARDED_FOR=env["REMOTE_ADDR"], HTTP_X_FORWARDED_PROTO="https")
        return app(env, send)

    server.set_app(proxy)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=shutil.which("chromium"))
            page = b.new_page(ignore_https_errors=True)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.set_default_timeout(45000)
            page.goto(origin)
            page.get_by_role("button", name="Create account", exact=True).click(timeout=20000)
            page.fill("#username", "browseruser")
            page.fill("#email", "browser@example.org")
            with page.expect_response("**/api/market/send_code") as sent:
                page.get_by_text("Send verification code").click()
            assert sent.value.ok
            page.fill("#code", mail[-1])
            pw = secrets.token_hex(12)
            for field in ("#password", "#confirm"):
                page.fill(field, pw)
            page.locator("form button.primary").click()
            expect(page.locator(".login")).to_contain_text("browseruser", timeout=15000)
            page.get_by_role("button", name="Account", exact=True).click()
            page.get_by_role("button", name="Sign out", exact=True).click()
            page.get_by_role("button", name="Forgot password?", exact=True).click()
            page.fill("#username", "browseruser")
            with page.expect_response("**/api/market/send_code") as sent:
                page.get_by_text("Send verification code").click()
            assert sent.value.ok
            page.fill("#code", mail[-1])
            updated = secrets.token_hex(16)
            page.fill("#password", updated)
            page.locator("form button.primary").click()
            expect(page.get_by_role("status")).to_contain_text("Password updated", timeout=15000)
            page.fill("#username", "browseruser")
            page.fill("#password", updated)
            page.locator("form button.primary").click()
            expect(page.locator(".login")).to_contain_text("browseruser", timeout=15000)
            page.goto(origin + "/lab")
            expect(page.get_by_role("button", name="Run simulation", exact=True)).to_be_visible(
                timeout=15000
            )
            expect(page.locator(".resultLine")).to_contain_text("18,750 bars", timeout=60000)
            assert not errors, errors
            b.close()
        print("Browser HTTPS signup, password reset, secure session, CSP and lab passed")
    finally:
        server.shutdown()


def main():
    assert json.loads(Path("docs/openapi.json").read_text()) == reference.document()
    assert all("/api/market/" + action in reference.document()["paths"] for action in contracts.ACTIONS)
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch.dict(os.environ),
        databases() as (src, dest),
        make_server("127.0.0.1", 0, None) as server,
    ):
        for key in list(os.environ):
            if key.startswith("PT_") or key.startswith("UPSTOX_"):
                del os.environ[key]
        root = Path(tmp)
        local_backup(root)
        origin = f"https://127.0.0.1:{server.server_port}"
        configure(root, origin, src, dest)
        mail = []
        with patch.object(identity, "deliver", lambda email, purpose, code: mail.append(code)):
            app = production.create_app()
            checks(root, app, origin, mail)
            browser(root, app, origin, server, mail)
        path = backup.backup(root)
        backup.restore(path)
        rejected(ValueError, lambda: backup.restore(path))
        with psycopg.connect(dest) as db:
            assert db.execute("SELECT count(*) FROM users").fetchone() == (2,)
            assert db.execute("SELECT count(*) FROM sessions").fetchone() == (0,)
            assert db.execute("SELECT owner FROM workspace").fetchone() == ("operator",)
        print("PostgreSQL encrypted backup and isolated restore passed")


if __name__ == "__main__":
    main()
