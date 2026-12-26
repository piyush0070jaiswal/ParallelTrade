"""Production email verification, password recovery and operator-provisioned owner MFA."""

import hmac
import os
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from contextlib import closing
from . import access, storage


def enabled():
    return bool(os.getenv("PT_ORIGIN"))


def deliver(address, purpose, code):
    message = EmailMessage()
    message["From"] = os.environ["PT_SMTP_FROM"]
    message["To"] = address
    message["Subject"] = "ParallelTrade verification"
    action = "create your account" if purpose == "register" else "reset your password"
    message.set_content(
        f"Use {code} to {action} within 10 minutes. Never share this code. If you did not request this, ignore the message."
    )
    with smtplib.SMTP_SSL(
        os.environ["PT_SMTP_HOST"],
        int(os.getenv("PT_SMTP_PORT", "465")),
        context=ssl.create_default_context(),
        timeout=8,
    ) as smtp:
        smtp.login(os.environ["PT_SMTP_USER"], storage.secret("PT_SMTP_PASSWORD", True))
        smtp.send_message(message)


def digest(name, purpose, email, code):
    return hmac.digest(
        storage.secret("PT_SECRET", True).encode(), f"{name}:{purpose}:{email}:{code}".encode(), "sha256"
    ).hex()


def request_code(connect, p):
    if not enabled():
        raise ValueError("Email verification is disabled.")
    name, purpose = p["name"].lower(), p["purpose"]
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        now = int(time.time())
        db.execute("DELETE FROM codes WHERE expires<=?", (now,))
        if purpose == "register":
            if "invite" in p:
                access.valid_invite(db, p["invite"])
            elif not access.status(db)[1]:
                raise ValueError("Registration is paused.")
            email = p.get("email", "").lower()
            if not email:
                raise ValueError("Enter your email address.")
            if (
                db.execute("SELECT 1 FROM users WHERE name=?", (name,)).fetchone()
                or db.execute("SELECT 1 FROM mail WHERE email=?", (email,)).fetchone()
            ):
                return {"sent": True}
        else:
            row = db.execute("SELECT email FROM mail WHERE name=?", (name,)).fetchone()
            if not row:
                return {"sent": True}
            email = row[0]
        if db.execute(
            "SELECT 1 FROM codes WHERE (email=? OR (name=? AND purpose=?)) AND expires>?",
            (email, name, purpose, now + 540),
        ).fetchone():
            return {"sent": True}
        code = f"{secrets.randbelow(10**8):08d}"
        db.execute(
            """INSERT INTO codes VALUES(?,?,?,?,?) ON CONFLICT(name,purpose) DO UPDATE SET
            email=excluded.email,digest=excluded.digest,expires=excluded.expires""",
            (name, purpose, email, digest(name, purpose, email, code), now + 600),
        )
    try:
        deliver(email, purpose, code)
    except (OSError, ValueError) as exc:
        raise RuntimeError("Mail delivery unavailable") from exc
    return {"sent": True}


def verify(db, user, purpose, p):
    row = db.execute(
        "SELECT email,digest,expires FROM codes WHERE name=? AND purpose=?", (user, purpose)
    ).fetchone()
    if (
        not row
        or row[2] <= time.time()
        or (purpose == "register" and row[0] != p.get("email", "").lower())
        or not hmac.compare_digest(row[1], digest(user, purpose, row[0], p.get("code", "")))
    ):
        access.failed(db, user)
    db.execute("DELETE FROM codes WHERE name=? AND purpose=?", (user, purpose))
    return row[0]


def owner_factor(db, user, p):
    import pyotp

    if not p.get("otp"):
        raise ValueError("Enter the owner authenticator code.")
    counter = int(time.time()) // 30
    totp = pyotp.TOTP(storage.secret("PT_OWNER_TOTP", True))
    if not totp.verify(p["otp"], for_time=counter * 30):
        access.failed(db, user)
    if not db.execute(
        """INSERT INTO used_otp VALUES(1,?) ON CONFLICT(id) DO UPDATE SET counter=excluded.counter
         WHERE used_otp.counter<excluded.counter RETURNING counter""",
        (counter,),
    ).fetchone():
        raise ValueError("Wait for the next authenticator code.")


def recover(db, p):
    if not enabled():
        raise ValueError("Recovery is disabled.")
    user = p["name"].lower()
    access.limit_attempts(db, user)
    email = verify(db, user, "recover", p)
    if not db.execute("SELECT 1 FROM mail WHERE name=? AND email=?", (user, email)).fetchone():
        raise PermissionError("Recovery unavailable.")
    salt = secrets.token_bytes(16)
    db.execute(
        "UPDATE users SET salt=?,digest=? WHERE name=?", (salt, access.derive(p["password"], salt), user)
    )
    db.execute("DELETE FROM failures WHERE name=?", (user,))
    db.execute("DELETE FROM sessions WHERE name=?", (user,))
    access.log(db, user, "Recovered password")
    return {"reset": True}
