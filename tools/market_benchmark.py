import json
import statistics
from market.research import backtest, catalog, snapshot, RULES, ROOT
import csv

meta = catalog()
folder = ROOT / "docs" / "evidence" / "market"
folder.mkdir(exist_ok=True, parents=True)
with (folder / "daily.csv").open("w") as f, (folder / "trials.csv").open("w") as g:
    w = csv.writer(f, lineterminator="\n")
    trials = csv.writer(g, lineterminator="\n")
    w.writerow(
        [
            "rule",
            "start",
            "end",
            "workers",
            "sessions",
            "closed",
            "net_inr",
            "return_pct",
            "max_dd_pct",
            "halt",
            "serial_ms",
            "parallel_ms",
            "ratio",
            "parallel_wins",
        ]
    )
    trials.writerow(["rule", "round", "serial_ns", "parallel_ns"])
    for rule in RULES:
        cfg = dict(start=meta["start"], end=meta["end"], rule=rule, workers=2, trials=21)
        r = backtest(cfg)
        serial, parallel = map(statistics.median, zip(*r["timings"]))
        w.writerow(
            [
                rule,
                cfg["start"],
                cfg["end"],
                2,
                len(r["dates"]),
                len(r["trades"]),
                r["pnl"] / 100,
                round(r["pnl"] / 100000, 3),
                round(r["drawdown"] * 100, 3),
                r["dates"][r["stopped"]] if r["stopped"] >= 0 else "",
                round(serial / 1e6, 4),
                round(parallel / 1e6, 4),
                round(serial / parallel, 3),
                sum(a > b for a, b in r["timings"]),
            ]
        )
        trials.writerows([rule, i + 1, *t] for i, t in enumerate(r["timings"]))
print((folder / "daily.csv").read_text())
(folder / "sources.json").write_text(json.dumps(snapshot()["sources"], indent=2) + "\n")
