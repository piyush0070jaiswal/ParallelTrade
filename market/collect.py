"""Download a private, reproducible research snapshot. No API keys required for history."""

import argparse
import csv
import hashlib
import io
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from urllib.request import Request, HTTPRedirectHandler, build_opener
from urllib.parse import quote

IST = timezone(timedelta(hours=5, minutes=30))
ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("PT_DATA", ROOT / "market-data"))
LIST = "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv"
API = "https://api.upstox.com/v3/historical-candle/"
INDEX = "NIFTY 50"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def open_provider(request, timeout):
    if request.type != "https" or request.host not in {
        "www.niftyindices.com",
        "nsearchives.nseindia.com",
        "api.upstox.com",
    }:
        raise ValueError("Unknown market data provider.")
    return build_opener(NoRedirect()).open(request, timeout=timeout)


def fetch(url):
    with open_provider(
        Request(url, headers={"User-Agent": "ParallelTrade/1.0 (market research)"}), timeout=20
    ) as res:
        return res.read(10_000_000)


def paise(x):
    return int((Decimal(str(x)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def candles(raw, minute=False):
    rows = {}
    for stamp, o, h, l, c, v, *_ in json.loads(raw)["data"]["candles"]:
        dt = datetime.fromisoformat(stamp)
        key = stamp[:16] if minute else stamp[:10]
        op, hi, lo, cl = map(paise, (o, h, l, c))
        if (
            key in rows
            or dt.utcoffset() != IST.utcoffset(None)
            or not 0 < lo <= min(op, cl)
            or not max(op, cl) <= hi <= 10**9
            or int(v) != v
            or v < 0
        ):
            raise ValueError(f"Invalid or duplicate bar {key}")
        rows[key] = [op, hi, lo, cl, int(v)]
    return [[k, *rows[k]] for k in sorted(rows)]


def collect(start, end, session, refresh=False):
    cache = DATA / "raw"
    cache.mkdir(parents=True, exist_ok=True)
    sources = {}

    def load(url):
        path = cache / hashlib.sha256(url.encode()).hexdigest()
        if refresh or not path.exists():
            for attempt in range(3):
                try:
                    data = fetch(url)
                    if not data or (url.startswith(API) and "candles" not in json.loads(data)["data"]):
                        raise ValueError("Missing feed")
                    path.write_bytes(data)
                    break
                except (OSError, ValueError):
                    if attempt == 2:
                        raise
                    time.sleep(2**attempt)
        data = path.read_bytes()
        sources[url] = {
            "sha256": hashlib.sha256(data).hexdigest(),
            "retrieved": datetime.fromtimestamp(path.stat().st_mtime, IST).isoformat(),
        }
        return data

    members = {}
    for row in csv.DictReader(io.StringIO(load(LIST).decode("utf-8-sig"))):
        members[row["Symbol"]] = dict(
            name=row["Company Name"], sector=row["Industry"], key="NSE_EQ|" + row["ISIN Code"]
        )
    if len(members) != 50 or not all(v["key"].startswith("NSE_EQ|INE") for v in members.values()):
        raise ValueError("Unexpected NIFTY 50 size")
    keys = {s: v["key"] for s, v in members.items()} | {INDEX: "NSE_INDEX|Nifty 50"}

    def get(sym):
        base = API + quote(keys[sym], safe="") + "/"
        daily = candles(load(base + f"days/1/{end}/{start}"))
        if len(daily) < 2 or daily[0][0] < start or daily[-1][0] > end:
            raise ValueError("Date range or data error for " + sym)
        minutes = []
        if sym != INDEX:
            minutes = candles(load(base + f"minutes/1/{session}/{session}"), True)
            minutes = [r for r in minutes if "09:15" <= r[0][11:] <= "15:29"]
        print(sym, len(daily), daily[0][0], daily[-1][0], len(minutes), flush=True)
        return sym, daily, minutes

    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(get, keys))
    history = {s: bars for s, bars, _ in results}
    expected = [
        (datetime.fromisoformat(session + "T09:15") + timedelta(minutes=i)).isoformat(timespec="minutes")
        for i in range(375)
    ]
    minutes = {s: rows for s, _, rows in results if [r[0] for r in rows] == expected}
    if len(minutes) != len(members):
        raise ValueError("Incomplete stock coverage for the minute session on " + session)
    last = history[INDEX][-1][0]
    for sym in members:
        if [b[0] for b in history[sym]] != [b[0] for b in history[INDEX] if b[0] >= history[sym][0][0]]:
            raise ValueError("Missing trading days in " + sym)
    checks = {}
    for day in sorted({session, last}):
        ref = (
            "https://nsearchives.nseindia.com/products/content/sec_bhavdata_full_"
            + date.fromisoformat(day).strftime("%d%m%Y")
            + ".csv"
        )
        official = {
            r["SYMBOL"]: paise(r["CLOSE_PRICE"])
            for r in csv.DictReader(io.StringIO(load(ref).decode("utf-8-sig")), skipinitialspace=True)
            if r["SERIES"].strip() == "EQ"
        }
        diff = {}
        for sym in members:
            value = next((r[4] for r in history[sym] if r[0] == day), None)
            if value != official.get(sym) or not value:
                diff[sym] = [value, official.get(sym)]
        checks[day] = {"matched": len(members) - len(diff), "exceptions": diff, "url": ref}
        if diff and day == last:
            raise ValueError(f"Check NSE prices or corporate actions on {day}: {diff}")
    print(checks)
    data = dict(
        members=members,
        history=history,
        minutes=minutes,
        session=session,
        checks=checks,
        sources=dict(sorted(sources.items())),
        start=start,
        end=end,
    )
    tmp = DATA / "snapshot.tmp"
    tmp.write_text(json.dumps(data, separators=(",", ":")))
    tmp.replace(DATA / "snapshot.json")
    print("Saved", sum(map(len, history.values())), "daily bars,", len(minutes) * 375, "minute bars")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default="2021-12-01")
    parser.add_argument("--end", default="2026-12-24")
    parser.add_argument("--session", default="2026-12-24")
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    collect(
        *(date.fromisoformat(d).isoformat() for d in (args.start, args.end, args.session)), args.refresh
    )
