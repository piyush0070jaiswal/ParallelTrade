"""Optional independent cross-check. Run from the project root after a release build."""

import csv
import random
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path


def generate(rng):
    symbols = [f"S{i:02}" for i in range(rng.randint(1, 20))]
    minutes = rng.randint(6, 100)
    initial = rng.randrange(0, 1000000)
    start = datetime.fromisoformat("2026-12-15T09:15:00+05:30")
    bars, records = [], []
    for i in range(minutes):
        data = {}
        for symbol in symbols:
            opening, close = rng.randint(5000, 30000), rng.randint(5000, 30000)
            volume = rng.choice([499, 500, 720])
            data[symbol] = opening, close, volume
            records.append([(start + timedelta(minutes=i)).isoformat(), symbol, opening,
                            max(opening, close), min(opening, close), close, volume])
        bars.append(data)
    rng.shuffle(records)
    return initial, bars, records


def run(initial, records, mode):
    with tempfile.TemporaryDirectory(dir="build") as temp:
        path = Path(temp)
        source, output = path / "test.csv", path / "out"
        with source.open("w", newline="") as f:
            f.write("start_ist,symbol,open_p,high_p,low_p,close_p,volume\n")
            csv.writer(f).writerows(records)
        subprocess.run(["build/paralleltrade", "simulate", "--input", source, "--output",
                        output, "--mode", mode, "--cash-paise", str(initial)],
                       check=True, stdout=subprocess.DEVNULL, timeout=30)
        result = {}
        for name in ["ledger", "portfolio", "decisions", "trades"]:
            with (output / f"{name}.csv").open() as f:
                result[name] = list(csv.DictReader(f))
        return result


def verify(initial, bars, result):
    # Use unbounded Python integers. Infer account values from outstanding costs
    # and positions independently of the engine's running totals.
    cash = initial
    held, pending = {}, {}
    trades, rejects, signals = [], [], []
    assert len(result["portfolio"]) == len(bars)
    for i, data in enumerate(bars):
        for symbol, cost in held.items():
            proceeds = data[symbol][0] * 10
            cash += proceeds
            trades.append((symbol, proceeds - cost))
        held = {}
        for symbol in list(pending):
            del pending[symbol]
            cost = data[symbol][0] * 10
            if cost <= min(2000000, cash - sum(pending.values())):
                cash -= cost
                held[symbol] = cost
            else:
                rejects.append(symbol)
        for symbol, (opening, close, volume) in data.items():
            action = "HOLD"
            if symbol in held:
                action = "SELL"
            elif (3 <= i < len(bars) - 2 and volume >= 500 and close > opening
                  and close > max(b[symbol][1] for b in bars[i-3:i])):
                action = "BUY"
                if 10 * close <= min(2000000, cash - sum(pending.values())):
                    pending[symbol] = 10 * close
                else:
                    rejects.append(symbol)
            signals.append((symbol, action))
        value = cash + sum(10 * data[s][1] for s in held)
        expected = [cash, sum(pending.values()), value, cash + sum(held.values()) - initial]
        keys = ["cash_p", "reserved_p", "value_p", "realized_p"]
        assert [int(result["portfolio"][i][k]) for k in keys] == expected, i
    assert signals == [(r["symbol"], r["signal"]) for r in result["decisions"]]
    assert trades == [(t["symbol"], int(t["pnl_p"])) for t in result["trades"]]
    assert rejects == [t["symbol"] for t in result["ledger"] if t["event"] == "REJECT"]
    return Counter(decisions=len(signals), trades=len(trades), rejections=len(rejects))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with Python assertions enabled")
    rng = random.Random(317)
    totals = Counter()
    for case in range(50):
        initial, bars, records = generate(rng)
        serial = run(initial, records, "serial")
        totals.update(verify(initial, bars, serial))
        for mode in ("pool", "partition", "dag", "adaptive", "precompute"):
            assert run(initial, records, mode) == serial, (case, mode)
    print("50 sessions matched in all six modes", dict(totals))
