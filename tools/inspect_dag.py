"""Validate an exported DAG trace and display one decision. Uses the Python standard library."""
import argparse
import csv
from itertools import islice
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def records(path):
    with path.open(newline="") as file:
        yield from csv.DictReader(file)


def inspect(folder, selected):
    require((folder / "status.txt").read_text().strip() == "complete"
            and not folder.name.endswith(".partial"), "incomplete run")
    report = folder / "comparison.txt"
    if report.exists():
        require(report.read_text().startswith("MATCH "), "comparison failed, see comparison.txt")
    meta, = records(folder / "manifest.csv")
    require(meta["schema_version"] == "2" and meta["mode"] == "dag" and int(meta["trace_rows"]),
            "expected a schema 2 DAG run with --trace")
    nodes = list(records(folder / "graph.csv"))
    size = len(nodes)
    require(size == int(meta["graph_nodes"]) == 5, "unexpected strategy graph")
    require(1 <= selected <= int(meta["decisions"]), "decision number out of range")
    trace = records(folder / "trace.csv")
    width = int(meta["symbols"])
    jobs = [0] * int(meta["workers"])
    saved = None
    decisions = 0
    for number, decision in enumerate(records(folder / "decisions.csv"), 1):
        decisions = number
        tasks = list(islice(trace, size))
        require(len(tasks) == size, f"missing tasks at decision {number}")
        group, symbol = divmod(number-1, width)
        offset = (number-1)*size + 1
        prior = [int(decision[f"prior_{i}_p"]) for i in range(1, 4) if decision[f"prior_{i}_p"]]
        maximum = str(max(prior)) if len(prior) == 3 else ""
        checks = [decision[key] for key in ("bullish", "volume_ok", "breakout")]
        expected = [maximum, *checks, str(int(checks == ["1", "1", "1"]))]
        for i, (node, task) in enumerate(zip(nodes, tasks)):
            key = f"task {offset+i}"
            require(task["run_id"] == meta["run_id"] and int(task["task_id"]) == offset+i
                    and int(task["group"]) == group and int(task["symbol_index"]) == symbol
                    and task["first_symbol"] == decision["symbol"]
                    and int(task["first_decision_id"]) == number, f"{key} incorrect identity")
            require(task["node_id"] == node["node_id"] == str(i) and task["node"] == node["name"],
                    f"{key} wrong node")
            require(task["output_value"] == expected[i], f"{key} inconsistent result")
            parents = [int(p) for p in node["parent_nodes"].split("|") if p]
            require(task["prerequisites"] == "|".join(str(offset+p) for p in parents),
                    f"{key} wrong prerequisites")
            ready, start, end = (int(task[k]) for k in ("ready_ns", "start_ns", "end_ns"))
            require(0 <= ready <= start <= end and all(int(tasks[p]["end_ns"]) <= ready
                                                       for p in parents), f"{key} invalid order")
            if task["dispatch"] == "queued":
                queued = int(task["enqueue_ns"])
                require(ready <= queued <= start and int(task["wait_ns"]) == start - queued,
                        f"{key} invalid queue wait")
            else:
                require(task["dispatch"] == "local" and not task["wait_ns"]
                        and not task["enqueue_ns"], f"{key} invalid local dispatch")
            worker = int(task["worker"])
            require(0 <= worker < len(jobs), f"{key} unknown worker")
            jobs[worker] += 1
        if number == selected:
            saved = decision, tasks
    require(next(trace, None) is None and decisions == int(meta["decisions"])
            and decisions * size == int(meta["trace_rows"]), "inconsistent trace length")
    require(jobs == [int(w["tasks"]) for w in records(folder / "workers.csv")], "worker totals differ")
    decision, tasks = saved
    print(f"Verified {sum(jobs)} tasks across {decisions} decisions.")
    print(f"Decision {selected}  {decision['bar_start_ist']}  {decision['symbol']}  "
          f"{decision['signal']} ({decision['reason']})")
    print("Task  Worker  Node           Prerequisites  Output       Start ns       End ns")
    for t in sorted(tasks, key=lambda t: int(t["start_ns"])):
        print(f"{t['task_id']:>4}  {t['worker']:>6}  {t['node']:<13}  "
              f"{t['prerequisites'] or '-':<13}  {t['output_value'] or 'n/a':>6}  "
              f"{t['start_ns']:>13}  {t['end_ns']:>11}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--decision", type=int, default=1, help="one-based decision number")
    args = parser.parse_args()
    try:
        inspect(args.folder, args.decision)
    except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
        parser.error(str(exc))
