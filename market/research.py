"""Private snapshot and deterministic daily replay API. Money is integer paise."""

import hashlib
import json
import math
import os
import statistics
import subprocess
from functools import lru_cache
from datetime import date
from .collect import DATA, ROOT, INDEX

RULES = ("Breakout", "Robust", "SMA", "RSI", "MACD", "Bollinger")


def revision():
    stat = (DATA / "snapshot.json").stat()
    return f"{stat.st_mtime_ns}-{stat.st_size}-{stat.st_ino}"


def snapshot():
    return _snapshot(revision())


@lru_cache(maxsize=1)
def _snapshot(version):
    raw = (DATA / "snapshot.json").read_bytes()
    data = json.loads(raw)
    # A shared file can have different inode numbers on different replicas.
    data["revision"] = hashlib.sha256(raw).hexdigest()[:24]
    data["lookup"] = {s: {b[0]: b for b in bars} for s, bars in data["history"].items()}
    return data


def catalog():
    d = snapshot()
    h = d["history"]
    return dict(
        revision=d["revision"],
        members=d["members"],
        session=d["session"],
        checks=d["checks"],
        start=h[INDEX][0][0],
        end=h[INDEX][-1][0],
        rules=RULES,
        minuteCount=len(d["minutes"]),
        daily=sum(len(h[s]) for s in d["members"]),
        counts={s: [len(h[s]), h[s][0][0]] for s in d["members"]},
        quotes={s: bars[-2:] for s, bars in h.items()},
        indexHistory=[[b[0], b[4]] for b in h[INDEX][-252:]],
        trends={s: [row[4] for row in history[-24:]] for s, history in h.items()},
    )


def minute_csv():
    return _csv(revision())


@lru_cache(maxsize=1)
def _csv(version):
    d = _snapshot(version)
    result = ["start_ist,symbol,open_p,high_p,low_p,close_p,volume"]
    for i in range(375):
        for sym, rows in sorted(d["minutes"].items()):
            stamp, *bar = rows[i]
            result.append(",".join([stamp + ":00+05:30", sym, *map(str, bar)]))
    return ("\n".join(result) + "\n").encode()


def stats(curve, trades, dates):
    peak = curve[0]
    dd = 0
    for v in curve:
        peak = max(peak, v)
        dd = max(dd, 1 - v / peak)
    returns = [b / a - 1 for a, b in zip(curve, curve[1:]) if a]
    std = statistics.stdev(returns) if len(returns) > 1 else 0
    gain = sum(max(0, t[-1]) for t in trades)
    loss = sum(max(0, -t[-1]) for t in trades)
    days = (date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days
    return dict(
        drawdown=dd,
        sharpe=statistics.mean(returns) * math.sqrt(252) / std if std else None,
        cagr=(curve[-1] / curve[0]) ** (365.25 / days) - 1 if days >= 365 else None,
        factor=gain / loss if loss else None,
        fees=sum(t[-2] for t in trades),
        wins=sum(t[-1] > 0 for t in trades),
        pnl=curve[-1] - curve[0],
    )


def integer(p, key, low, high, default=None):
    v = p.get(key, default)
    if type(v) != int or not low <= v <= high:
        raise ValueError(f"{key} must be an integer between {low} and {high}.")
    return v


def backtest(config, *, build=ROOT / "build"):
    d = snapshot()
    h = d["lookup"]
    names = config.get("symbols", [])
    rule = config.get("rule", "Breakout")
    if (
        not isinstance(names, list)
        or len(names) > 50
        or any(not isinstance(s, str) or s not in d["members"] for s in names)
        or rule not in RULES
    ):
        raise ValueError("Check stocks and strategy.")
    names = sorted(set(names or d["members"]))
    start = date.fromisoformat(config.get("start", "")).isoformat()
    end = date.fromisoformat(config.get("end", "")).isoformat()
    dates = [day for day in h[INDEX] if start <= day <= end]
    hold = integer(config, "hold", 1, 60, 1)
    if (
        len(dates) < max(5, hold + 2)
        or start < d["history"][INDEX][0][0]
        or end > d["history"][INDEX][-1][0]
    ):
        raise ValueError("Choose a longer range within the available history.")
    workers = min(len(names), integer(config, "workers", 1, 8, 2))
    trials = integer(config, "trials", 1, 31, 5)
    capital = integer(config, "capital", 1000, 100000000, 100000) * 100
    header = [
        len(names),
        len(dates),
        workers,
        hold,
        integer(config, "fee", 0, 200, 10),
        integer(config, "slip", 0, 200, 5),
        integer(config, "allocation", 1, 100, 10),
        integer(config, "limit", 1, 50, 8),
        integer(config, "halt", 1, 100, 20),
        trials,
        capital,
        rule,
    ]
    rows = [" ".join(map(str, header))]
    for day in dates:
        for s in names:
            b = h[s].get(day)
            if b is None and day >= d["history"][s][0][0]:
                raise ValueError(f"Missing {s} on {day}. Select a different period.")
            rows.append(f"{b[1]} {b[4]} {b[5]}" if b else "0 0 0")
    binary = "research.exe" if os.name == "nt" else "research"
    exe = build / binary
    if not exe.exists():
        exe = build / "Release" / binary
    proc = subprocess.run([exe], input="\n".join(rows), capture_output=True, text=True, timeout=35)
    if proc.returncode:
        raise ValueError(
            "Serial verification failed."
            if proc.returncode == 4
            else "Daily replay failed. Check the source data."
        )
    r = json.loads(proc.stdout)
    if sum(t[-1] for t in r["trades"]) != r["curve"][-1] - capital:
        raise ValueError("Trade ledger does not reconcile.")
    r.update(
        stats(r["curve"], r["trades"], dates),
        dates=dates,
        benchmark=[h[INDEX][day][4] for day in dates],
        symbols=names,
        workers=workers,
        partial=[s for s in names if dates[0] not in h[s]],
        config=config,
    )
    return r
