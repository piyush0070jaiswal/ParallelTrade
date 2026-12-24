"""Run from the repository root after a release build."""
from collections import defaultdict
import csv
from pathlib import Path
from statistics import median
from subprocess import run
from tempfile import TemporaryDirectory

program = Path("build/paralleltrade")
source = Path("viewer/samples/day.csv")


def engine(*args):
    return run([program, *args], capture_output=True, text=True, check=True, timeout=60).stdout


def check(root):
    reference = root/"serial"
    for mode in ("serial", "pool", "partition", "dag", "adaptive", "precompute"):
        dest = root/mode
        opts = [] if mode == "serial" else ["--workers", "4", "--trace"]
        engine("simulate", "--input", source, "--output", dest,
               "--mode", mode, "--strategy", "robust31", *opts)
        assert engine("compare", "--reference", reference, "--candidate", dest).startswith("MATCH ")
        for file in ("decisions.csv", "portfolio.csv", "trades.csv", "ledger.csv"):
            assert (dest/file).read_bytes() == (reference/file).read_bytes()
    history = defaultdict(list)
    count = hits = 0
    with (reference/"decisions.csv").open() as data:
        for row in csv.DictReader(data):
            prior = history[row["symbol"]]
            close = int(row["close_p"])
            window = prior[-31:]
            expected = False
            if len(window) == 31:
                center = median(window)
                mad = median(abs(price-center) for price in window)
                expected = close > center + 2*mad
            assert row["robust_ok"] == str(int(expected))
            if row["signal"] == "BUY":
                assert expected
                hits += 1
            prior.append(close)
            count += 1
    assert hits > 0
    with (root/"precompute/trace.csv").open() as data:
        traces = list(csv.DictReader(data))
        assert len(traces) == 375
        assert all(int(t["count"]) == len(history) and int(t["stride"]) == 1 for t in traces)
    args = ["batch", "--input",source, "--strategy","robust31",
            "--balances-paise","10000000,0,150000,150000"]
    seq, par = [list(csv.DictReader(engine(*args,"--workers",str(w)).splitlines())) for w in (1,4)]
    for rows in (seq,par):
        assert len(rows)==4
        for r in rows:
            assert int(r.pop("batch_ns"))>0
            r.pop("workers")
    assert seq == par
    print(f"All six modes matched. Checked {count} robust filters, {hits} buy requests and four accounts.")


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run with assertions enabled")
    with TemporaryDirectory(dir="build") as folder:
        check(Path(folder))
