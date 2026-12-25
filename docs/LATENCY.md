# Breakout replay latency in 1.1

Two workers beat serial at the median and p99 on both real NSE workloads. Some individual replays took longer. Use one optimized worker for daily Breakout when minimizing overhead is more important than parallelism. Two workers gave the lowest median and p99 for the minute replay here.

## Results in milliseconds

Each pair used the same data and configuration. A win means strictly less elapsed time than the serial replay in that trial.

| Replay | Pairs | Serial median | Two-worker median | Median speedup | Serial p99 | Two-worker p99 | p99 reduction | Wins |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Daily | 768 | 1.178 | 0.317 | 3.72× | 7.951 | 3.584 | 54.9% | 727 (94.7%) |
| Minute, repeated | 768 | 2.861 | 1.539 | 1.86× | 25.944 | 13.597 | 47.6% | 675 (87.9%) |
| Minute, first use | 320 | 3.153 | 1.975 | 1.60× | 12.653 | 9.212 | 27.2% | 268 (83.8%) |

[Repeated results](evidence/latency/summary.csv) · [Trials](evidence/latency/trials.csv) · [First use](evidence/latency/first/summary.csv) · [First-use trials](evidence/latency/first/trials.csv)

The daily improvement comes largely from scanning adjacent prices and packing candidate symbols into bits. The optimized one-worker daily scan measured 0.260 ms median and 2.093 ms p99 in separate batches. The minute one-worker path measured 1.894 ms median and 17.405 ms p99. Two workers improved the minute median by 18.8% over that path. Four workers measured 1.787 ms and 15.877 ms.

## Comparison with version 1.0

Separate processes alternated versions by batch. Daily parallel p99 fell from 10.117 to 3.584 ms. Minute parallel p99 rose from 10.851 to 13.597 ms while its serial control also rose from 12.800 to 25.944 ms. The shared machine exhibited considerable variation.

To compare revisions more closely, a second test ran both two-worker implementations with the same serial control in one process. It used all six execution orders equally across 1,200 rounds after one warm-up. Every result matched the same reference. The updated implementation won 962 rounds against serial and 672 against the previous implementation. Its p99 was 23.1% below serial and 25.7% below version 1.0. The size of the improvement depends on machine load and test conditions.

| Minute engine | Median | p95 | p99 |
|---|---:|---:|---:|
| Serial | 3.378 | 10.511 | 18.725 |
| 1.0 parallel | 2.527 | 9.090 | 19.369 |
| 1.1 parallel | 2.181 | 8.514 | 14.399 |

[Revision comparison](evidence/latency/revisions/summary.csv) · [All rounds](evidence/latency/revisions/trials.csv)

## Workload and correctness

The private snapshot contains 62,473 daily stock bars from 1 December 2021 through 24 December 2026 and 18,750 one-minute bars on 24 December 2026. [Data provenance and assumptions](MARKETS.md) cover the NIFTY 50 list from NSE Indices, the historical candles from Upstox and the limits of a fixed current universe. One real intraday session limits how far these results generalize.

- Daily uses default costs, sizing, holding period and risk limits. Both paths still evaluate the full price history. After a drawdown halt with no positions, both fill remaining marks with cash. All trades, daily equity values, skipped entries and halt dates matched across builds. The run closed 848 trades at ₹78,389.66.
- The minute precompute engine schedules blocks dynamically. The submitting thread can finalize ready blocks in chronological order while helpers process later blocks. Independent holds finish locally. Pending bits preserve ascending symbol order for cash, rejections, next-open fills and exits. A bounded team reuses helpers within the calling thread. A fresh process creates a fresh team.
- The minute engine verified every decision, ledger event and portfolio mark against serial. The 1.1 parallel exports of decisions, trades, ledger and portfolio also matched the 1.0 serial files byte for byte. The session closed 1,415 trades at ₹99,503.00. Timing fields naturally vary.

## Method and reproduction

Linux, GCC 14.2, C++20 Release, four CPU equivalents of quota. The measured quantity is wall time for one complete in-memory replay. It excludes process launch, file parsing, downloads, post-run verification, CSV export and the UI. Per-decision trace clocks have different origins across modes. These measurements describe neither live order latency nor exchange fills. Percentiles use nearest rank for p95 and p99 and the ordinary median for p50. All timed samples were kept.

Daily pairs alternate order over 32 batches of 24 trials. Each batch includes setup on first use. Repeated minute batches warm up each mode once, then rotate serial and one, two and four workers with balanced order. The minute serial observation is shared across worker counts for each trial. The first-use test launches a separate process per engine per trial, alternates their order and includes helper startup inside the timed simulation. It does not measure process teardown. The separate tests ran at different times.

From the project root with the private snapshot present, run the following commands.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure
python3 tests/check_daily.py
python3 -m tools.latency
python3 -m tools.latency --first-pairs 320 --out work/first
```

Add `--previous PATH` to the repeated benchmark to include a directory containing the 1.0 research and speed binaries. For the same-process comparison, run `python3 -m tools.compare_revisions` in a Linux checkout containing git revision `e9e39d3`. It builds a temporary renamed copy of the old precompute function and the same simulation entry point, linked with the current libraries. Results go under `work/`.
