# Single-portfolio breakout performance · 0.8

This test uses the original three-close breakout rule with one portfolio, ₹100,000 starting cash, ten shares per trade and the original cash cap, rejections, next-open fills and holding period. No Robust 31 filter, additional strategy, artificial CPU work, batch of accounts or pacing is involved.

## Replay measurements

500 symbols, 375 minutes and 187,500 decisions. Each row uses the same data and one account. Smaller times are faster.

| Engine | Median | Middle 50% of times | Speedup over serial | Faster trials |
|---|---:|---:|---:|---:|
| Serial | 24.53 ms | 23.28–27.28 ms | 1.00× | — |
| Precompute, 1 worker | 26.48 ms | 21.90–28.78 ms | 0.93× | 14/32 |
| Precompute, 2 workers | 18.12 ms | 15.75–23.22 ms | 1.35× | 25/32 |
| Precompute, 4 workers | 21.05 ms | 14.42–26.10 ms | 1.17× | 21/32 |

Two workers cut the full-day median time by 26.1%. Against the same Precompute implementation with one worker, the two-worker speedup was 1.46×. The fastest configuration can change with the CPU and the operating system.

The six-minute sample has only 3,000 decisions. Serial took 0.2634 ms versus 0.2746 ms on two workers and 0.4011 ms on four. One-worker Precompute took 0.2225 ms. That last result includes no parallel execution. Use Serial for a small replay if choosing between Serial and multiple threads.

## Complete command

Eight additional paired trials launched the CLI from scratch and included process startup, CSV reading, simulation, writing and validating the results. Serial took a median 653.48 ms and four-worker Precompute took 432.62 ms, a 1.51× speedup with seven wins. The complete command also parallelizes the three large CSV writers. This test measures two configurations only, so it cannot identify the fastest worker count for export. It excludes dashboard requests, ZIP compression, GUI rendering and subsequent cross-checks.

## What remains ordered

The previous offline mode saved a matrix of checks before scanning every symbol for exits, entries and decisions. The new mode writes directly to the final array. Each worker seeds its block using up to three prior closes. It flags any possible new order and any symbol that could have entered at this open. The first minute of each later block always takes the ordered path. No worker reads uncommitted results from another block.

With the current one-bar holding rule, a symbol without a prior entry signal cannot be held at this close. If it also has no entry signal now, its answer is a HOLD with the normal hold reason. Workers finalize only these independent decisions. If the holding period, fill model or order lifetime changes, revisit this condition first.

The coordinator processes blocks in ascending time order, starting as soon as the first block is ready. It resolves exits before entries, then processes the pending symbols in their original order through Account::commit. It checks the portfolio at every close. Reservation failures, gaps, sales and competing buys still use the same Account implementation. The last position and cash checks remain mandatory. Worker errors are propagated before results can be published.

Precompute still samples every decision once. Latency now measures time from replay start until that decision is final. Independent holds can finish out of order. Other modes time from the current minute's evaluation. Compare elapsed wall time across modes, not latency percentiles.

## Reproduce

Build from the project root with GCC or Clang and a standard library supporting C++20 chrono formatting. The benchmark script expects a single-configuration Release build.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel 4
ctest --test-dir build --output-on-failure
python3 tests/check_random.py
python3 tests/check_strategy.py
python3 tools/breakout_speed.py --output runs/breakout
```

The dashboard preset **Breakout benchmark** selects the full-day file, the original strategy and two workers. It automatically includes one serial reference. No tracing or all-mode sweep is required. Each interactive run measures one trial and may differ from the reported median. For a quick command-line comparison on the bundled data, run the following commands using fresh output directories.

```sh
./build/paralleltrade simulate --input fixtures/breakout-day.csv --mode serial --output runs/base
./build/paralleltrade simulate --input fixtures/breakout-day.csv --mode precompute --workers 2 --output runs/two
./build/paralleltrade compare --reference runs/base --candidate runs/two
```

## Audit trail

The synthetic full day uses seed 1601. The in-memory harness loads it once and measures full simulate calls with a monotonic clock. Timing includes allocation, thread creation and joining, signal evaluation, every financial update and the per-decision clocks. Input, output, returned-result destruction and verification are outside this measurement. One warm-up per configuration precedes 32 rounds in counterbalanced order. CLI rounds alternate which process runs first. Speedup divides the matching median serial time by the candidate median. Wins compare trials in the same round.

All 256 timed in-memory replays matched the serial decisions, ledger and portfolio arrays. All 16 measured CLI runs produced identical decisions, ledger, trades and portfolio CSVs. The four files also matched archived output from the original serial engine, including 15,716 closed trades and ₹100,079.60 ending cash. Tested with GCC 14.2, Release -O3, on a four-core Linux cloud quota. No CPU-specific tuning or link-time optimization was enabled.

[Summary and quartiles](evidence/phase8/summary.csv) · [Raw trials](evidence/phase8/trials.csv) · [Environment and file hashes](evidence/phase8/environment.json) · [Previous release](PERFORMANCE.md)
