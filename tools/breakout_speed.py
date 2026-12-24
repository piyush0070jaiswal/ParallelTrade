"""Compare one ordinary breakout portfolio with serial using identical data and cash."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path
import statistics
import subprocess
import tempfile
from time import perf_counter_ns

import benchmark


def replay(build, source, name, repeats):
    text = subprocess.check_output([build/"speed", source, str(repeats), "--breakout"], text=True)
    return [dict(workload=name, **r) for r in csv.DictReader(io.StringIO(text))]


def exported(build, source, repeats, folder):
    # Alternate which process runs first. Validate the published business files
    # against both the paired run and the warm-up's serial reference.
    rows = []
    digests = {}
    for i in range(-1, repeats):
        modes = ["serial", "precompute"]
        if i >= 0 and i%2 == 0:
            modes.reverse()
        for mode in modes:
            workers = 1 if mode == "serial" else 4
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                target = Path(tmp)/"run"
                args = [build/"paralleltrade", "simulate", "--input", source, "--output", target,
                        "--mode", mode, "--workers", str(workers)]
                start = perf_counter_ns()
                subprocess.run(args, check=True, stdout=subprocess.DEVNULL)
                elapsed = perf_counter_ns() - start
                for file in ("decisions", "ledger", "trades", "portfolio"):
                    h = hashlib.sha256((target/(file+".csv")).read_bytes()).hexdigest()
                    if digests.setdefault(file,h) != h:
                        raise RuntimeError(f"Financial output mismatch in {mode} {file}")
                if i >= 0:
                    rows.append(dict(workload="cli",trial=i,strategy="breakout",mode=mode,
                                     portfolios=1,workers=workers,elapsed_ns=elapsed,verification="MATCH"))
    return rows, digests


def summarize(rows, repeats, cli_repeats):
    groups = {}
    for row in rows:
        key = row["workload"], row["mode"], int(row["workers"])
        trial = int(row["trial"])
        times = groups.setdefault(key, {})
        if (trial in times or row["verification"] != "MATCH" or int(row["elapsed_ns"]) <= 0
                or row["strategy"] != "breakout" or int(row["portfolios"]) != 1):
            raise ValueError("Invalid measurement")
        times[trial] = int(row["elapsed_ns"])/1e6
    table = []
    for name in ("day","sample","cli"):
        base = groups[name,"serial",1]
        configs = [("serial",1),("precompute",4)] if name=="cli" else [
            ("serial",1), ("precompute",1), ("precompute",2), ("precompute",4)]
        for mode, workers in configs:
            data = groups[name,mode,workers]
            n = cli_repeats if name=="cli" else repeats
            if set(data) != set(range(n)):
                raise ValueError("Incomplete trials")
            med = statistics.median(data.values())
            q1,_,q3 = statistics.quantiles(data.values(),method="inclusive")
            table.append(dict(workload=name,mode=mode,workers=workers,repeats=n,
                              median_ms=round(med,4),q1_ms=round(q1,4),q3_ms=round(q3,4),
                              speedup=round(statistics.median(base.values())/med,4),
                              wins=sum(data[i]<base[i] for i in data)))
    return table


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,default=Path("build"))
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--repeats",type=int,default=32)
    p.add_argument("--cli-repeats",type=int,default=8)
    args = p.parse_args()
    if not 4 <= args.repeats <= 1000 or args.repeats%4 or args.cli_repeats<2 or args.cli_repeats%2:
        p.error("Use multiples of four for replay (4–1000) and positive even counts for CLI.")
    args.seed, args.sizes, args.minutes = 1601,[500],375
    args.workers, args.strategy, args.modes = [1,2,4],"breakout",["serial","precompute"]
    args.capacity, args.pace_us, args.stress_rounds = 4096,0,0
    build = args.build.resolve()
    out = args.output
    meta = benchmark.describe(build,args)
    meta["cli_repeats"] = args.cli_repeats
    meta["cpu_max"] = Path("/sys/fs/cgroup/cpu.max").read_text().strip() if Path("/sys/fs/cgroup/cpu.max").exists() else None
    meta["warmups_per_case"] = 1
    for line in (build/"CMakeCache.txt").read_text().splitlines():
        if line.startswith(("PT_IPO:", "PT_NATIVE:")):
            meta[line.split(":")[0]]=line.split("=")[1]
    out.mkdir(parents=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        source = Path(tmp)/"day.csv"
        meta["input_sha256"] = benchmark.fixture(source,args.seed,500,375)
        sample = Path("fixtures/burst500.csv")
        meta["sample_sha256"] = hashlib.sha256(sample.read_bytes()).hexdigest()
        rows = replay(build,source,"day",args.repeats)
        rows.extend(replay(build,sample,"sample",args.repeats))
        benchmark.write_table(out/"trials.csv",rows)
        print("Checked full-day and six-minute replays. Measuring complete CLI runs.",flush=True)
        cli, meta["business_sha256"] = exported(build,source,args.cli_repeats,tmp)
        rows.extend(cli)
    table = summarize(rows,args.repeats,args.cli_repeats)
    benchmark.write_table(out/"trials.csv",rows)
    benchmark.write_table(out/"summary.csv",table)
    (out/"environment.json").write_text(json.dumps(meta,indent=2)+"\n")
    print((out/"summary.csv").read_text())


if __name__ == "__main__":
    main()
