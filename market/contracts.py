"""The API reference and runtime checks use the same closed request schemas."""

import json
import re
from .research import RULES


def number(a, b):
    return dict(type="integer", minimum=a, maximum=b)


def string(a, b, pattern=None):
    result = dict(type="string", minLength=a, maxLength=b)
    if pattern:
        result["pattern"] = pattern
    return result


def choice(*values):
    return dict(type="string", enum=list(values))


def obj(required="", **fields):
    return {
        "type": "object",
        "properties": fields,
        "additionalProperties": False,
        "required": required.split(),
    }


date = string(10, 10, r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")
symbol = string(1, 48)
config = obj(
    "start end",
    start=date,
    end=date,
    rule=choice(*RULES),
    symbols=dict(type="array", items=symbol, maxItems=50),
    workers=number(1, 8),
    trials=number(1, 31),
    hold=number(1, 60),
    capital=number(1000, 10**8),
    fee=number(0, 200),
    slip=number(0, 200),
    allocation=number(1, 100),
    limit=number(1, 50),
    halt=number(1, 100),
)
name = string(3, 32, r"^[A-Za-z0-9_]+$")
password = string(10, 128)
invite = string(1, 128)
email = string(5, 254, r"^[a-zA-Z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
code = string(8, 8, r"^[0-9]{8}$")
auth = dict(name=name, password=password, invite=invite, code=code, otp=string(6, 6, r"^[0-9]{6}$"))
book = dict(mode=choice("replay", "live"), version=number(0, 2**53 - 1))
flag = dict(type="boolean")
ACTIONS = {
    **dict.fromkeys("me logout guest signout_others catalog pulse admin".split(), obj()),
    **dict.fromkeys("restore suspend revoke".split(), obj("target", target=name)),
    **dict.fromkeys("bars quote watch".split(), obj("symbol", symbol=symbol)),
    **dict.fromkeys("test save".split(), obj("config", config=config)),
    "login": obj("name password", **auth),
    "register": obj("name password", **auth, email=email),
    "send_code": obj(
        "name purpose", name=name, purpose=choice("register", "recover"), email=email, invite=invite
    ),
    "recover": obj("name password code", name=name, password=password, code=code),
    "check_invite": obj("invite", invite=invite),
    "registration": obj("enabled", enabled=flag),
    "password": obj("current password", current=password, password=password),
    "marks": obj("step", step=number(0, 374)),
    "alert": obj("symbol target", symbol=symbol, target=number(0, 10**9), above=flag),
    "forget": obj("index", index=number(0, 11)),
    "reset": obj("mode version", **book),
    "advance": obj("mode version step", **book, step=number(1, 375)),
    "order": obj(
        "mode version symbol qty side",
        **book,
        symbol=symbol,
        qty=number(1, 10000),
        side=choice("Buy", "Sell"),
        price=number(1, 10**9),
    ),
}


def valid(s, v):
    t = s["type"]
    if t == "object":
        return (
            type(v) is dict
            and set(s["required"]) <= v.keys() <= s["properties"].keys()
            and all(valid(s["properties"][k], x) for k, x in v.items())
        )
    if t == "integer":
        return type(v) is int and s["minimum"] <= v <= s["maximum"]
    if t == "boolean":
        return type(v) is bool
    if t == "array":
        return type(v) is list and len(v) <= s["maxItems"] and all(valid(s["items"], x) for x in v)
    if type(v) is not str or "\x00" in v or re.search(r"[\ud800-\udfff]", v):
        return False
    if "enum" in s:
        return v in s["enum"]
    return s["minLength"] <= len(v) <= s["maxLength"] and (
        "pattern" not in s or re.fullmatch(s["pattern"], v)
    )


def validate(action, p):
    if action not in ACTIONS or not valid(ACTIONS[action], p):
        raise ValueError("Missing, unexpected or invalid request fields.")
    if action == "alert" and p["target"] and "above" not in p:
        raise ValueError("Select an alert direction.")
    if action == "order" and p["mode"] == "live" and "price" not in p:
        raise ValueError("A current price is required.")


def parse(raw):
    def unique(pairs):
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("Repeated field.")
        return data

    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        raise ValueError("Invalid JSON request.") from None
