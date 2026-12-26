"""Owner bootstrap and session isolation using a disposable copy of the service DB."""

import sys, tempfile, threading, json, urllib.request, urllib.error, secrets
from pathlib import Path
from contextlib import closing

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dashboard
from market import service, access


class Session:
    def __init__(self, base):
        self.base = base
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor())

    def call(self, action, status=200, **body):
        req = urllib.request.Request(
            self.base + "/api/market/" + action,
            json.dumps(body).encode(),
            {"X-PT": "research", "Content-Type": "application/json"},
        )
        try:
            response = self.opener.open(req)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            result = json.load(response)
            assert response.code == status, (action, response.code, result.get("error"))
            return result


def check(base):
    def issue():
        with closing(service.connect()) as db, db:
            return access.invite_owner(db)

    first, code = issue(), issue()
    a, b, c, d = [Session(base) for _ in range(4)]
    pw = secrets.token_hex(12)

    def creds(name):
        return dict(name=name, password=pw)

    assert not c.call("check_invite", invite=first)["valid"]
    assert c.call("check_invite", invite=code)["valid"]
    assert c.call("me")["name"] is None
    a.call("register", 422, **creds("member"), owner=True)
    assert not a.call("register", **creds("member"))["owner"]
    assert not d.call("guest")["owner"]
    for client in (a, b, d):
        for action in ("admin", "registration", "suspend", "revoke", "restore"):
            client.call(
                action,
                403,
                **(
                    {"enabled": False}
                    if action == "registration"
                    else {}
                    if action == "admin"
                    else {"target": "member"}
                ),
            )
    b.call("register", 422, invite=first, **creds("wrong"))
    assert b.call("register", invite=code, **creds("operator"))["owner"]
    assert not c.call("check_invite", invite=code)["valid"]
    c.call("register", 422, invite=code, **creds("wrong"))
    try:
        issue()
    except ValueError:
        pass
    else:
        raise AssertionError("second owner")
    result = b.call("admin")
    assert len(result["users"]) == 2 and all(
        "digest" not in i and "state" not in i for i in result["users"]
    )
    b.call("suspend", 422, target="operator")
    b.call("registration", enabled=False)
    c.call("register", 422, **creds("blocked"))
    c.call("login", **creds("member"))
    assert a.call("me")["sessions"] == 2
    a.call("signout_others")
    assert c.call("me")["name"] is None
    c.call("login", **creds("member"))
    new = secrets.token_hex(16)
    a.call("password", 422, current="wrong-password", password=new)
    a.call("password", current=pw, password=new)
    assert c.call("me")["name"] is None
    c.call("login", 422, **creds("member"))
    c.call("login", name="member", password=new)
    b.call("revoke", target="member")
    assert all(x.call("me")["name"] is None for x in (a, c))
    c.call("login", name="member", password=new)
    b.call("suspend", target="member")
    assert c.call("me")["name"] is None
    c.call("login", 403, name="member", password=new)
    b.call("restore", target="member")
    c.call("login", name="member", password=new)
    b.call("logout")
    b.call("admin", 403)
    assert b.call("login", **creds("operator"))["owner"]
    assert b.call("registration", enabled=True)["registration"]
    print(
        "Verified owner invitation, role enforcement, registration controls, suspension, password changes and session revocation"
    )


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory(dir="build") as tmp,
        dashboard.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler) as server,
    ):
        service.DATA = Path(tmp)
        server.transfer = None
        threading.Thread(target=server.serve_forever, daemon=True).start()
        check(f"http://127.0.0.1:{server.server_port}")
        # Isolate the per-account limit from the preceding IP-based auth budget.
        with tempfile.TemporaryDirectory(dir="build") as other:
            service.DATA = Path(other)
            client = Session(f"http://127.0.0.1:{server.server_port}")
            pw = secrets.token_hex(12)
            for _ in range(6):
                client.call("login", 422, name="unknown", password=pw)
            client.call("login", 429, name="unknown", password=pw)
        server.shutdown()
