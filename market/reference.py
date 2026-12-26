"""Generate the machine-readable API contract with python -m market.reference."""

import json
from .contracts import ACTIONS

ADMINS = "admin suspend restore revoke registration".split()
MEMBERS = "signout_others password".split()
SESSION = "order advance reset watch alert forget save".split()


def param(name, where="header", values=None):
    return {
        "name": name,
        "in": where,
        "required": name != "strategy",
        "schema": {"type": "string", **({"enum": values} if values else {})},
    }


def document():
    paths = {}
    generic = {"type": "object"}
    errors = {
        str(code): {
            "description": label,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": ["error"],
                        "properties": {"error": {"type": "string"}},
                    }
                }
            },
        }
        for code, label in [
            (403, "Forbidden"),
            (413, "Body limit"),
            (415, "Content type"),
            (422, "Invalid request or credentials"),
            (429, "Wait 60 seconds"),
            (503, "Unavailable"),
        ]
    }
    for key, schema in ACTIONS.items():
        role = (
            "Owner"
            if key in ADMINS
            else "Member"
            if key in MEMBERS
            else "Session"
            if key in SESSION
            else "Public"
        )
        result = (
            "Workspace settings and members"
            if role == "Owner"
            else {
                "catalog": "Universe, history dates, trends and latest closing bars",
                "pulse": "NSE session, next opening, latest verified close, refresh status and fresh Upstox prices by ticker in paise",
                "bars": "Daily and minute arrays in timestamp, open, high, low, close, volume order",
                "test": "Serial-verified curve, trades, timing trials and risk metrics",
                "marks": "Map from ticker to closing price in paise",
                "quote": "Fresh paper price and timestamp",
                "send_code": "Generic acknowledgement",
                "recover": "Password reset acknowledgement",
                "check_invite": "Invitation validity",
            }.get(
                key,
                "Current account, role, session count, watchlist, alerts, saved configurations and paper books",
            )
        )
        paths["/api/market/" + key] = {
            "post": {
                "operationId": key,
                "tags": [role],
                "security": [] if role == "Public" else [{"session": []}],
                "parameters": [param("X-PT", values=["research"])],
                "requestBody": {"required": True, "content": {"application/json": {"schema": schema}}},
                "responses": {
                    "200": {"description": result, "content": {"application/json": {"schema": generic}}},
                    **errors,
                },
            }
        }
    paths["/api/simulate"] = {
        "post": {
            "operationId": "simulate",
            "parameters": [param("X-ParallelTrade")]
            + [
                param(n, "query", v)
                for n, v in {
                    "mode": ["serial", "pool", "dag", "partition", "adaptive", "precompute", "batch"],
                    "strategy": ["breakout", "robust31"],
                    "cash": None,
                    "capacity": None,
                    "workers": None,
                    "all": ["0", "1"],
                    "trace": ["0", "1"],
                    "steal": ["0", "1"],
                }.items()
            ],
            "requestBody": {"required": True, "content": {"text/csv": {"schema": {"type": "string"}}}},
            "responses": {
                "200": {
                    "description": "Replay archive or batch results",
                    "content": {"application/zip": {}, "application/json": {"schema": generic}},
                },
                **errors,
            },
        }
    }
    for key, mime in [
        ("health/live", "application/json"),
        ("health/ready", "application/json"),
        ("metrics", "text/plain"),
        ("sources.json", "application/json"),
        ("market.csv", "text/csv"),
        ("template.csv", "text/csv"),
        ("breakout-day.csv", "text/csv"),
    ]:
        paths["/" + key] = {
            "get": {
                "security": [{"monitoring": []}] if key == "metrics" else [],
                "responses": {"200": {"description": key, "content": {mime: {}}}},
            }
        }
    return {
        "openapi": "3.1.0",
        "info": {
            "title": "ParallelTrade research API",
            "version": "1.4.0",
            "description": "Same-origin paper trading. Money is integer paise except backtest capital in rupees. POST JSON is limited to 8192 bytes. Registration requires verified email in production and owner access also requires TOTP.",
        },
        "components": {
            "securitySchemes": {
                "session": {"type": "apiKey", "in": "cookie", "name": "pt_session"},
                "monitoring": {"type": "http", "scheme": "bearer"},
            }
        },
        "paths": paths,
    }


if __name__ == "__main__":
    print(json.dumps(document(), indent=2))
