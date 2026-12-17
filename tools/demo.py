"""Build the offline viewer examples using the compiled engine in fresh directories."""
import argparse
import csv
import random
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from benchmark import fixture


def day(path):
    rng = random.Random(827)
    start = datetime.fromisoformat("2026-12-15T09:15:00+05:30")
    names = ["ALPHA", "BETA", "DELTA", "GAMMA", "NOVA", "ORBIT", "SIGMA", "ZEN"]
    prices = [14350, 31410, 21500, 46150, 17250, 52400, 32350, 18250]
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("start_ist,symbol,open_p,high_p,low_p,close_p,volume".split(","))
        for t in range(375):
            drift = [15, 2, -9, 23, 6, -15, 17, 12, -3, 20, -10, 14, 4, 16, 5][t // 25]
            for i, name in enumerate(names):
                op = prices[i] + rng.randint(-35, 35)
                close = op + drift + rng.randint(-103, 103)
                prices[i] = close
                writer.writerow([(start+timedelta(minutes=t)).isoformat(), name, op,
                                 max(op, close)+12, min(op, close)-8, close, rng.randint(230, 1850)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("viewer/samples"))
    parser.add_argument("--engine", type=Path, default=Path("build/paralleltrade"))
    args = parser.parse_args()
    root = args.output
    root.mkdir(parents=True)
    for name in ["day", "burst"]:
        data = root / (name + ".csv")
        if name == "day":
            day(data)
        else:
            fixture(data, 919, 50, 12)
        serial = root / (name + "-serial")
        common = [args.engine, "simulate", "--input", data]
        subprocess.run([*common, "--output", serial], check=True)
        for variant in (["adaptive"] if name == "day" else ["on", "off", "split"]):
            dest = root / variant
            extra = [] if name == "day" else [
                "--stealing", "off" if variant == "off" else "on",
                "--dispatch-ns", "10000", "--estimate-ns", "100000" if variant == "split" else "6000"]
            subprocess.run([*common, "--mode", "adaptive", "--workers", "4", "--trace",
                            *extra, "--output", dest], check=True)
            subprocess.run([args.engine, "compare", "--reference", serial, "--candidate", dest,
                            "--output", dest / "comparison.txt"], check=True)


if __name__ == "__main__":
    main()
