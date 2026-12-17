"""Run the final campaigns independently from the project root, without tracing."""
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import benchmark


def evaluate(root):
    root.mkdir(parents=True)
    archive = root / "report"
    archive.mkdir()
    records = []
    campaigns = [("paced",50,["--pace-us","1000"]), ("burst",500,[]),
                 ("stress",50,["--stress-rounds","10000"])]
    for name, count, flags in campaigns:
        out = root / name
        subprocess.run([sys.executable,"tools/benchmark.py","--output",str(out),"--workers","4",
                        "--repeats","5","--minutes","375","--sizes",str(count),
                        "--seed","1601",*flags],check=True)
        for file in ["environment.json","measurements.csv"]:
            shutil.copyfile(out / file, archive / (name+"-"+file))
        with (out/"summary.csv").open() as f:
            records.extend(dict(workload=name,**row) for row in csv.DictReader(f))
    benchmark.write_table(archive/"summary.csv",records)


if __name__=="__main__":
    evaluate(Path(sys.argv[1]))
