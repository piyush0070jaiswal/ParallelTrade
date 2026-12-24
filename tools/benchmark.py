"""Reproducible scheduling benchmark. Use a Release build and a fresh output folder."""
import argparse
import csv
import hashlib
import json
import platform
import random
import statistics
import subprocess
from datetime import datetime, timedelta
from pathlib import Path


def fixture(path, seed, symbols, minutes):
    """Deterministic synthetic OHLCV bars with a simultaneous burst every minute."""
    rng = random.Random(seed)
    start = datetime.fromisoformat("2026-12-15T09:15:00+05:30")
    prices = [10000 + 10 * i for i in range(symbols)]
    with path.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow("start_ist,symbol,open_p,high_p,low_p,close_p,volume".split(","))
        for t in range(minutes):
            stamp = (start + timedelta(minutes=t)).isoformat()
            for i, price in enumerate(prices):
                opening = price + rng.randint(-10, 10)
                close = opening + rng.randint(-80, 80)
                writer.writerow([stamp, f"S{i:04}", opening, max(opening, close) + 3,
                                 min(opening, close) - 3, close, rng.randint(300, 999)])
                prices[i] = close
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_table(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def describe(build, args):
    cache = (build / "CMakeCache.txt").read_text().splitlines()
    settings = {line.split(":")[0]: line.split("=", 1)[1] for line in cache
                if line.startswith(("CMAKE_BUILD_TYPE:", "CMAKE_CXX_COMPILER:",
                                    "CMAKE_CXX_FLAGS:", "CMAKE_CXX_FLAGS_RELEASE:"))}
    flags = settings["CMAKE_CXX_FLAGS"] + " " + settings["CMAKE_CXX_FLAGS_RELEASE"]
    if settings["CMAKE_BUILD_TYPE"] != "Release" or "sanitize" in flags:
        raise ValueError("Use a Release build without sanitizers")
    compiler = subprocess.check_output([settings["CMAKE_CXX_COMPILER"], "--version"], text=True)
    cpu = platform.processor()
    info = Path("/proc/cpuinfo")
    if info.exists():
        cpu = next((s.split(":", 1)[1].strip() for s in info.read_text().splitlines()
                    if s.startswith("model name")), cpu)
    return dict(compiler=compiler.splitlines()[0], flags=flags.strip(), machine=platform.machine(),
                system=platform.system(), cpu=cpu, python=platform.python_version(),
                strategy=args.strategy, seed=args.seed, minutes=args.minutes, repeats=args.repeats, workers=args.workers,
                queue_capacity=args.capacity, modes=args.modes, sizes=args.sizes, pace_us=args.pace_us, stress_rounds=args.stress_rounds,
                workload="CPU stress" if args.stress_rounds else "Paced" if args.pace_us else "Burst")


def summarize(rows):
    summaries = []
    for n in sorted({r["symbols"] for r in rows}):
        data = [r for r in rows if r["symbols"] == n]
        serial = statistics.median(int(r["elapsed_ns"]) for r in data if r["mode"] == "serial")
        for mode, workers in dict.fromkeys((r["mode"], r["workers"]) for r in data):
            subset = [r for r in data if (r["mode"], r["workers"]) == (mode, workers)]

            def median(key):
                return statistics.median(float(r[key]) for r in subset)

            elapsed = median("elapsed_ns")
            speedup = serial / elapsed
            summary = dict(symbols=n, mode=mode, workers=workers, repeats=len(subset),
                           samples_per_run=subset[0]["samples"], elapsed_ms=round(elapsed/1e6, 6),
                           speedup=round(speedup, 6), efficiency_pct=round(100*speedup/int(workers), 4))
            for key in ("p50_us", "p95_us", "p99_us", "bars_per_second", "cpu_seconds",
                        "cpu_pct", "peak_rss_bytes", "memory_pct", "peak_queue", "producer_waits"):
                summary[key] = round(median(key), 6) if all(r[key] for r in subset) else ""
            summaries.append(summary)
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--build", type=Path, default=Path("build"))
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--minutes", type=int, default=375)
    parser.add_argument("--seed", type=int, default=317)
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4])
    parser.add_argument("--modes", nargs="+", choices=["pool", "partition", "dag", "adaptive", "precompute"],
                        default=["pool", "partition", "dag", "adaptive"])
    parser.add_argument("--strategy", choices=["breakout", "robust31"], default="breakout")
    parser.add_argument("--capacity", type=int, default=4096)
    parser.add_argument("--sizes", type=int, nargs="+", default=[1, 50, 500])
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--pace-us", type=int, default=0)
    group.add_argument("--stress-rounds", type=int, default=0)
    args = parser.parse_args()
    if min(args.sizes)<1 or min(args.stress_rounds,args.pace_us)<0:
        parser.error("Invalid workload parameters")
    if not (6 <= args.minutes <= 375 and args.repeats >= 1 and args.capacity > 0
            and all(1 <= w <= 256 for w in args.workers)):
        parser.error("Require 6–375 minutes, positive repeats and capacity, and 1–256 workers.")
    if args.pace_us and "precompute" in args.modes:
        parser.error("Precompute requires unpaced input")
    program = args.build.resolve() / "paralleltrade"
    metadata = describe(args.build, args)
    out = args.output
    out.mkdir(parents=True)
    (out / "environment.json").write_text(json.dumps(metadata, indent=2) + "\n")
    variants = [("serial", 1)] + [(mode, w) for mode in dict.fromkeys(args.modes)
                                  for w in dict.fromkeys(args.workers)]
    rows = []
    for n in dict.fromkeys(args.sizes):
        root = out / f"symbols-{n}"
        root.mkdir()
        data = root / "input.csv"
        digest = fixture(data, args.seed, n, args.minutes)
        reference = root / "0-serial-1"
        for trial in range(args.repeats):
            # Rotate to reduce order bias. Trial zero establishes the reference.
            offset = trial % len(variants)
            for mode, workers in variants[offset:] + variants[:offset]:
                dest = root / f"{trial}-{mode}-{workers}"
                cmd = [program, "simulate", "--strategy", args.strategy, "--mode", mode, "--input", data, "--output", dest]
                if args.pace_us:
                    cmd += ["--pace-us", str(args.pace_us)]
                if args.stress_rounds:
                    cmd += ["--stress-rounds", str(args.stress_rounds)]
                if mode != "serial":
                    cmd += ["--workers", str(workers), "--queue-capacity", str(args.capacity)]
                subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, timeout=180)
                with (dest / "metrics.csv").open() as f:
                    metrics, = csv.DictReader(f)
                if (metrics.get("controlled","0") != "0" or metrics["trace"] != "0" or int(metrics["samples"]) != n * args.minutes
                        or int(metrics["elapsed_ns"]) <= 0 or metrics["mode"] != mode
                        or int(metrics["workers"]) != (min(workers,args.minutes) if mode=="precompute" else workers)):
                    raise ValueError(f"Invalid measurements at {dest}")
                report = subprocess.check_output([program, "compare", "--reference", reference,
                                                  "--candidate", dest, "--output", dest / "comparison.txt"],
                                                 text=True, timeout=120)
                with (dest / "manifest.csv").open() as f:
                    manifest, = csv.DictReader(f)
                rows.append(dict(symbols=n, trial=trial, input_sha256=digest, **metrics,
                                 **{f"manifest_{k}": v for k,v in manifest.items()},
                                 comparison=report.strip()))
                write_table(out / "measurements.csv", rows)
            print(f"{n} symbols, repetition {trial+1} verified", flush=True)
    # A failed or incomplete comparison aborts before any speedup table is published.
    write_table(out / "summary.csv", summarize(rows))


if __name__ == "__main__":
    main()
