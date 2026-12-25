"""Paired Breakout wall-time benchmark. Run from the project root with python -m tools.latency."""

import argparse
import csv
from pathlib import Path
import statistics
import subprocess
import tempfile

from market.research import backtest, catalog, minute_csv

BATCH = 24


def minute_runs(build, path):
    out = subprocess.check_output([build / "speed", path, str(BATCH), "--breakout"], text=True)
    groups = [{} for _ in range(BATCH)]
    for row in csv.DictReader(out.splitlines()):
        if row["verification"] != "MATCH" or row["strategy"] != "breakout":
            raise RuntimeError(row)
        key = 0 if row["mode"] == "serial" else int(row["workers"])
        group = groups[int(row["trial"])]
        if key in group:
            raise RuntimeError("Duplicate measurement")
        group[key] = int(row["elapsed_ns"])
    for group in groups:
        for workers in (1, 2, 4):
            yield workers, group[0], group[workers]


def write_csv(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def report(rows, folder):
    folder.mkdir(parents=True, exist_ok=True)
    write_csv(folder / "trials.csv", rows)
    summary = []
    for label, session, workers in sorted({(r["build"], r["session"], r["workers"]) for r in rows}):
        pairs = [
            (r["serial_ns"], r["optimized_ns"])
            for r in rows
            if (r["build"], r["session"], r["workers"]) == (label, session, workers)
        ]
        n = len(pairs)
        metrics = dict(
            build=label, session=session, workers=workers, pairs=n, wins=sum(a > b for a, b in pairs)
        )
        for name, values in zip(("serial", "optimized"), zip(*pairs)):
            v = sorted(values)
            for percentile, ns in (
                (50, statistics.median(v)),
                (95, v[(95 * n - 1) // 100]),
                (99, v[(99 * n - 1) // 100]),
            ):
                metrics[f"{name}_p{percentile}_ms"] = ns / 1e6
        metrics["median_speedup"] = round(metrics["serial_p50_ms"] / metrics["optimized_p50_ms"], 4)
        metrics["p99_reduction_pct"] = round(
            100 * (1 - metrics["optimized_p99_ms"] / metrics["serial_p99_ms"]), 2
        )
        summary.append(metrics)
        print(*metrics.values(), flush=True)
    write_csv(folder / "summary.csv", summary)


def first_runs(build, minute, count):
    for i in range(count):
        times = {}
        for mode in ("serial", "parallel") if i % 2 == 0 else ("parallel", "serial"):
            out = subprocess.check_output([build / "speed", minute, "1", f"--first-{mode}"], text=True)
            (row,) = csv.DictReader(out.splitlines())
            if row["verification"] != "MATCH" or row["mode"] != (
                "serial" if mode == "serial" else "precompute"
            ):
                raise RuntimeError(row)
            times[mode] = int(row["elapsed_ns"])
        yield dict(
            build="current",
            session="minute_first",
            batch=i,
            trial=0,
            workers=2,
            serial_ns=times["serial"],
            optimized_ns=times["parallel"],
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, default=Path("build"))
    parser.add_argument(
        "--previous",
        type=Path,
        help="Optional directory containing previous research and speed binaries",
    )
    parser.add_argument("--batches", type=int, default=32)
    parser.add_argument("--out", type=Path, default=Path("work/latency"))
    parser.add_argument(
        "--first-pairs",
        type=int,
        default=0,
        help="Run a separate cold minute benchmark instead of repeated replays",
    )
    args = parser.parse_args()
    if args.batches < 1:
        parser.error("need at least one batch")
    builds = [("current", args.build)]
    if args.previous:
        builds.append(("previous", args.previous))
    info = catalog()
    print(info["start"], info["end"], info["daily"], info["session"], flush=True)
    config = dict(start=info["start"], end=info["end"], rule="Breakout", trials=BATCH)
    oracle = None
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        minute = Path(tmp) / "session.csv"
        minute.write_bytes(minute_csv())
        if args.first_pairs > 0:
            report(list(first_runs(args.build, minute, args.first_pairs)), args.out)
            return
        for batch in range(args.batches):
            for label, build in builds if batch % 2 == 0 else reversed(builds):

                def record(session, trial, workers, a, b):
                    rows.append(
                        dict(
                            build=label,
                            session=session,
                            batch=batch,
                            trial=trial,
                            workers=workers,
                            serial_ns=a,
                            optimized_ns=b,
                        )
                    )

                for workers in (2, 1) if label == "current" else (2,):
                    result = backtest(dict(**config, workers=workers), build=build)
                    outputs = [result[k] for k in ("trades", "curve", "stopped", "skipped")]
                    if oracle is None:
                        oracle = outputs
                        print(
                            "Daily trades, closing paise:",
                            len(result["trades"]),
                            result["curve"][-1],
                            flush=True,
                        )
                    if outputs != oracle or len(result["timings"]) != BATCH:
                        raise RuntimeError("Daily replay mismatch")
                    for i, (a, b) in enumerate(result["timings"]):
                        record("daily", i, workers, a, b)
                for i, (w, a, b) in enumerate(minute_runs(build, minute)):
                    record("minute", i // 3, w, a, b)
            print(batch + 1, end=" ", flush=True)
    print()
    report(rows, args.out)


if __name__ == "__main__":
    main()
