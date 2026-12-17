# Phase 3 · Parallel replay results

**All 147 runs matched the serial business records.** Serial had the lowest median elapsed time for all three workloads. The crossover where parallel execution becomes faster was not observed for this strategy and machine.

## Elapsed time by workload

Each cell is the median wall time in milliseconds across seven runs of a 375-minute synthetic session. The two parallel columns use four workers, matching the environment's effective CPU quota. The [complete table](evidence/phase3/summary.csv) includes one and two workers.

| Symbols | Decisions per run | Serial | Shared pool | Stable partitions |
|---:|---:|---:|---:|---:|
| 1 | 375 | 0.066 | 15.011 | 10.765 |
| 50 | 18,750 | 3.378 | 31.782 | 60.407 |
| 500 | 187,500 | 25.683 | 107.930 | 81.776 |

## What happened at 500 symbols

| Mode | Worker count | Bars/s | P50 µs | P95 µs | P99 µs | Speedup | Worker efficiency |
|---|---:|---:|---:|---:|---:|---:|---:|
| Serial | 1 | 7,300,670 | 16.90 | 48.63 | 254.75 | 1.000× | 100% |
| Pool | 4 | 1,737,236 | 164.26 | 379.73 | 1,062.26 | 0.238× | 5.95% |
| Partition | 4 | 2,292,835 | 92.20 | 438.77 | 1,400.24 | 0.314× | 7.85% |

The pool scheduled 500 jobs per minute. Four stable partitions needed only four jobs per minute. Both waited for the slowest worker before committing decisions. These jobs perform just three cheap checks per symbol. The results are consistent with scheduling and synchronization overhead outweighing the savings from parallel evaluation. This experiment does not isolate the cost of each operation.

One partition worker was the fastest worker configuration for 500 symbols at 36.86 ms. Even that was slower than serial. For this workload, use serial as the default. In the next experiment measure how much the dependency graph adds to each decision before attempting to tune it.

## Measurement method and caveats

- [Environment](evidence/phase3/environment.json) · Linux x86-64, AMD EPYC 7763, four cores of CPU quota, 16 GiB memory limit, GCC 14.2 with release optimizations. Shared cloud performance varies. For 500 symbols the seven serial runs ranged from 21.64 to 59.31 ms. Do not assume these timings apply to a laptop.
- [Raw measurements](evidence/phase3/measurements.csv) · Three input sizes, seven configurations and seven repetitions. Each configuration runs in a separate process. The order rotates by one position on each repetition. The first serial result at each size is the reference. Only validated, untraced runs are included. All repeated serial runs also passed comparison.
- The session and worker team are created before the timed loop. The monotonic timer covers replay through the final portfolio and history update. It excludes CSV loading, thread creation, shutdown, output writing and comparison. Decision latency starts before dispatch of the whole group and ends after the coordinator commits each symbol. It includes queue and group waiting time. Each percentile is the median of seven per-run nearest-rank percentiles.
- Speedup divides serial median elapsed time by the mode's median. Efficiency divides that ratio by compute worker count. The coordinator is additional to the listed parallel workers. CPU percentage uses process CPU time divided by elapsed time and the available core quota. Peak memory includes input loading and is sampled before export from the process high-water mark. Memory percentage uses the effective memory limit.
- The [three-repetition pilot](evidence/phase3/pilot.csv) is kept separately. Serial times for 500 symbols ranged from 28.23 to 102.87 ms, and an apparent one-worker gain did not repeat. The pilot used a process memory counter that can include the launcher's earlier peak. The main run uses Linux VmHWM for the executable. The two datasets are not pooled.
- These are accelerated synthetic sessions with no artificial CPU stress, fees or slippage. The 4,096-slot limit exceeded the largest group. One-slot tests separately exercised backpressure. Timing runs have no task trace or sanitizer overhead.

## Correctness and failure checks

The contention test makes each worker wait for the other in turn. Both schedules reserve ALPHA first, reject BETA, and finish with ₹1,592.50. One-worker and one-slot tests verify the queue bound, completion, exception handling, cancellation and clean restart. Ctrl+C was also tested during both 500-symbol parallel replays. Both left an incomplete directory and no published result.

The CLI tests alter a buy fill and a decision to verify the reported event, field and values. They check that incomplete runs cannot pass comparison. The randomized test checks 50 sessions against an independent calculation and compares both parallel outputs with serial. It covered 25,331 decisions, 1,322 round trips and 1,641 rejected orders.

See the [release tests](evidence/phase3-release.txt), [address and undefined behavior tests](evidence/phase3-sanitizers.txt) and [thread safety tests](evidence/phase3-tsan.txt). Separate diagnostic replays of the competing-cash fixture demonstrate [serial](evidence/phase3/serial-trace.csv), [pool](evidence/phase3/pool-trace.csv) and [partition](evidence/phase3/partition-trace.csv) task timing. Their timings do not belong to the benchmark runs.

## Reproduce

Use the [build instructions](../README.md#build-and-run), then run from the project root. The benchmark needs a new output directory. The Python tools use only the standard library.

```sh
python3 tests/check_random.py
python3 tools/benchmark.py --output runs/phase3 --modes pool partition --repeats 7 --workers 1 2 4 --seed 317
```

The output contains generated inputs and hashes, an environment record, individual simulation folders and comparison reports, measurements and a summary. If a comparison fails, inspect the report in that run's folder. No summary ranking is published for a failed campaign.
