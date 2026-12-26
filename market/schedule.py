"""NSE cash sessions from Upstox. Use exchange timestamps even on special weekends."""

import json
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from .collect import IST, fetch

MARKET = "https://api.upstox.com/v2/market/"


def write_json(path, value):
    path = Path(path)
    out = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False, encoding="utf8")
    tmp = Path(out.name)
    try:
        with out:
            json.dump(value, out, allow_nan=False, separators=(",", ":"))
        tmp.chmod(0o640)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def read_json(path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError):
        return {}


def rows(endpoint):
    raw = json.loads(fetch(MARKET + endpoint))
    if raw.get("status") != "success" or not isinstance(raw.get("data"), list):
        raise ValueError("Calendar unavailable")
    return raw["data"]


def timing(day):
    result = [r for r in rows("timings/" + day.isoformat()) if r["exchange"] == "NSE"]
    if not result:
        return None
    if len(result) != 1:
        raise ValueError("Ambiguous session")
    start, end = [
        datetime.fromtimestamp(result[0][key] / 1000, IST) for key in ("start_time", "end_time")
    ]
    if start.date() != day or end.date() != day or end <= start:
        raise ValueError("Invalid NSE session")
    return start, end


def calendar(now):
    today = now.date()
    session = timing(today)
    label = ""
    if not session:
        try:
            label = next(
                (
                    r["description"]
                    for r in rows("holidays")
                    if r["date"] == today.isoformat() and "NSE" in r["closed_exchanges"]
                ),
                "",
            )
        except (KeyError, ValueError, OSError, TypeError):
            pass
        label = label or ("Weekend" if today.weekday() >= 5 else "Exchange holiday")
    # Include today's closing time so readers can transition without waiting for the worker.
    targets = []
    for back in range(15):
        day = today - timedelta(days=back)
        slot = timing(day) if back else session
        if not slot:
            continue
        regular = (slot[0].strftime("%H:%M"), slot[1].strftime("%H:%M")) == ("09:15", "15:30")
        targets.append(dict(day=day.isoformat(), close=slot[1].timestamp(), regular=regular))
        if regular and slot[1] <= now:
            break
    if not any(r["regular"] and r["close"] <= now.timestamp() for r in targets):
        raise ValueError("No completed regular session")
    following = None
    if not session or now >= session[1]:
        try:
            for ahead in range(1, 12):
                slot = timing(today + timedelta(days=ahead))
                if slot:
                    following = slot[0].isoformat()
                    break
        except (OSError, ValueError, KeyError, TypeError):
            pass
    return dict(
        asof=now.timestamp(),
        day=today.isoformat(),
        holiday=label,
        opens=session[0].isoformat() if session else None,
        closes=session[1].isoformat() if session else None,
        following=following,
        targets=targets,
    )


def state(cal, now):
    day = now.date().isoformat()
    if cal.get("day") != day or not 0 <= now.timestamp() - cal.get("asof", 0) < 1800:
        return {"phase": "unknown", "day": day, "target": None, "session": None}
    if not cal["opens"]:
        phase = "holiday"
    elif now < datetime.fromisoformat(cal["opens"]):
        phase = "preopen"
    elif now < datetime.fromisoformat(cal["closes"]):
        phase = "open"
    else:
        phase = "closed"
    done = [r for r in cal["targets"] if r["close"] <= now.timestamp()]
    target = done[0]
    return dict(
        phase=phase,
        day=day,
        holiday=cal["holiday"],
        opens=cal["opens"],
        closes=cal["closes"],
        nextOpen=cal["opens"] if phase == "preopen" else cal["following"],
        target=target["day"],
        session=next(r["day"] for r in done if r["regular"]),
        due=target["close"] + 600,
    )
