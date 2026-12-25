"""Differential tests of daily risk limits, sparse listings and partition boundaries."""

import json
import random
import subprocess
import sys
from pathlib import Path

RULES = ("Breakout", "Robust", "SMA", "RSI", "MACD", "Bollinger")


def run(engine, data):
    result = json.loads(subprocess.check_output([engine], input=data, text=True, timeout=10))
    del result["timings"]
    return result


def main(previous=None):
    rng = random.Random(7903)
    count = 0
    for n, days in ((1, 5), (2, 32), (17, 67), (49, 124), (50, 257)):
        listed = [rng.randrange(days + 1) for _ in range(n)]
        listed[0] = 0
        bars = []
        for day in range(days):
            for stock in range(n):
                if day < listed[stock]:
                    bars.append("0 0 0")
                    continue
                price = 10000 + rng.randrange(5000)
                bars.append(
                    f"{price} {price + rng.randrange(-750, 900)} {rng.choice([0, 499, 500, 700, 1200])}"
                )
        for rule in RULES:
            for hold, fee, slip, limit, halt in ((1, 0, 0, 8, 100), (min(12, days - 2), 200, 100, 2, 1)):
                ref = None
                for workers in [1, 2, 4, 8]:
                    header = (
                        f"{n} {days} {workers} {hold} {fee} {slip} 15 {limit} {halt} 3 10000000 {rule}"
                    )
                    data = "\n".join([header, *bars])
                    current = run(Path("build/research"), data)
                    if ref is None:
                        ref = run(previous, data) if previous else current
                    if current != ref:
                        raise RuntimeError(header)
                    count += 1
    print(f"Daily replay matched in {count} configurations across six rules")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)
