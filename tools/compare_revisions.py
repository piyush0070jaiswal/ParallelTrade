"""Compare v1.0 and v1.1 in a single Linux Release binary sharing one serial control."""

from pathlib import Path
import csv
import statistics
import subprocess
import tempfile

from market.research import minute_csv


def main():
    folder = Path("work/revisions")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        source = subprocess.check_output(
            ["git", "show", "e9e39d3:src/simulation/precompute.cpp"], text=True
        )
        (path / "previous.cpp").write_text(
            source.replace("void precompute(", "void previous_precompute(")
        )
        source = Path("src/simulation/serial.cpp").read_text()
        (path / "entry.cpp").write_text(
            source.replace("Result simulate(", "Result previous_simulate(").replace(
                "        precompute(", "        previous_precompute("
            )
        )
        (path / "declaration.hpp").write_text(
            Path("src/simulation/precompute.hpp")
            .read_text()
            .replace("void precompute(", "void previous_precompute(")
        )
        binary = path / "compare"
        subprocess.run(
            [
                "c++",
                "-std=c++20",
                "-DNDEBUG",
                "-O3",
                "-Isrc",
                "-include",
                path / "declaration.hpp",
                path / "entry.cpp",
                path / "previous.cpp",
                "tools/compare_revisions.cpp",
                "build/libsimulation.a",
                "build/libreplay.a",
                "-pthread",
                "-o",
                binary,
            ],
            check=True,
        )
        bars = path / "data.csv"
        bars.write_bytes(minute_csv())
        result = subprocess.check_output([binary, bars], text=True)
    (folder / "trials.csv").write_text(result)
    trials = list(csv.DictReader(result.splitlines()))
    with (folder / "summary.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["mode", "trials", "p50_ms", "p95_ms", "p99_ms", "current_faster_than_mode"])
        for mode in ["serial", "previous", "current"]:
            v = sorted(int(row[mode + "_ns"]) for row in trials)
            n = len(v)
            wins = (
                sum(int(row["current_ns"]) < int(row[mode + "_ns"]) for row in trials)
                if mode != "current"
                else ""
            )
            writer.writerow(
                [
                    mode,
                    n,
                    statistics.median(v) / 1e6,
                    v[(95 * n - 1) // 100] / 1e6,
                    v[(99 * n - 1) // 100] / 1e6,
                    wins,
                ]
            )
    print((folder / "summary.csv").read_text())


if __name__ == "__main__":
    main()
