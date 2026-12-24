"""Reproducible in-memory single and batch comparisons against the same serial work."""
import argparse
import csv
import json
from pathlib import Path
import statistics
import subprocess
import tempfile

import benchmark


def summarize(rows, repeats):
    groups = {}
    for row in rows:
        key = row["strategy"], row["mode"], int(row["portfolios"]), int(row["workers"])
        if row["verification"] != "MATCH" or int(row["elapsed_ns"]) <= 0:
            raise ValueError("Unverified or invalid timing")
        group = groups.setdefault(key, {})
        trial = int(row["trial"])
        if trial in group:
            raise ValueError("Duplicate trial")
        group[trial] = int(row["elapsed_ns"]) / 1e6

    if len(groups) != 15 or any(set(g) != set(range(repeats)) for g in groups.values()):
        raise ValueError("Incomplete measurement set")
    table = []
    for (strategy, mode, accounts, workers), trials in groups.items():
        ref = groups[(strategy, "batch" if accounts > 1 else "serial", accounts, 1)]
        times = list(trials.values())
        median = statistics.median(times)
        quartiles = statistics.quantiles(times, method="inclusive")
        table.append(dict(strategy=strategy, mode=mode, portfolios=accounts, workers=workers,
                          repeats=repeats, median_ms=round(median, 3), q1_ms=round(quartiles[0], 3),
                          q3_ms=round(quartiles[2], 3),
                          speedup=round(statistics.median(ref.values()) / median, 3),
                          faster_trials=sum(t < ref[i] for i,t in trials.items())))
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build", type=Path, default=Path("build"))
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--repeats", type=int, default=9)
    p.add_argument("--symbols", type=int, default=500)
    p.add_argument("--minutes", type=int, default=375)
    p.add_argument("--seed", type=int, default=1601)
    args = p.parse_args()
    if not (2 <= args.repeats <= 1000 and 1 <= args.symbols and 34 <= args.minutes <= 375
            and args.symbols * args.minutes <= 200000):
        p.error("Use 2–1000 trials, 34–375 minutes and up to 200,000 bars.")
    args.workers, args.sizes = [1,2,4], [args.symbols]
    args.pace_us = args.stress_rounds = 0
    args.strategy, args.modes = ["breakout", "robust31"], ["serial","precompute","adaptive","partition","batch"]
    args.capacity = 4096
    meta = benchmark.describe(args.build, args)
    for line in (args.build / "CMakeCache.txt").read_text().splitlines():
        if line.startswith(("PT_NATIVE:", "PT_IPO:")):
            meta[line.split(":")[0]] = line.split("=")[1]
    quota = Path("/sys/fs/cgroup/cpu.max")
    meta["cpu_max"] = quota.read_text().strip() if quota.exists() else None
    meta["timing"] = "Wall time of full simulate or simulate_batch call, including thread setup, excluding input, export and verification"
    meta["warmups_per_case"] = 1
    meta["batch_cash_paise"] = list(range(1000000,8000001,1000000))
    out = args.output
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        src = Path(tmp) / "market.csv"
        meta["input_sha256"] = benchmark.fixture(src,args.seed,args.symbols,args.minutes)
        (out/"environment.json").write_text(json.dumps(meta,indent=2)+"\n")
        with (out/"trials.csv").open("w") as file:
            subprocess.run([args.build.resolve()/"speed",src,str(args.repeats)],stdout=file,check=True)
    with (out/"trials.csv").open() as file:
        table = summarize(csv.DictReader(file),args.repeats)
    benchmark.write_table(out/"summary.csv",table)
    print((out/"summary.csv").read_text())


if __name__ == "__main__":
    main()
