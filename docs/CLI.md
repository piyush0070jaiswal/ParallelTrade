# ParallelTrade command-line guide

## Build and run

Use CMake 3.20 or newer, a build tool and a C++20 compiler with chrono formatting support. Tested with GCC 14.2, GNU Make and CMake 3.31.10. No external C++ libraries are needed.

Run these commands from the repository root with CMake available on your PATH.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure --timeout 30
./build/paralleltrade validate --input fixtures/two_symbols.csv
./build/paralleltrade replay --input fixtures/two_symbols.csv
```

Validation should report `Valid: 12 rows, 6 groups, 2 symbols`. Replay writes a CSV header and 24 event rows. Use shell redirection to save the stream to a separate file. Diagnostics go to standard error. Exit codes are 0 for success, 1 for a run, data or I/O error, 2 for command usage and 3 for a comparison mismatch.

## Run a paper simulation

Use a new output directory for each run. Both examples work from the project root after the build above.

```sh
./build/paralleltrade simulate --input fixtures/two_symbols.csv --output runs/default
./build/paralleltrade simulate --input fixtures/competing_cash.csv --cash-paise 160000 --output runs/contention
```

| Scenario | What happens | Final balance |
|---|---|---|
| [Default](../fixtures/expected/default/) | ALPHA buys ten shares at ₹102.25 and sells them at ₹101.50. BETA holds because volume is 499. | ₹99,992.50 |
| [Competing buys](../fixtures/expected/contention/) | BETA volume rises to 500. Both qualify, but ALPHA reserves ₹1,020 first. The remaining ₹580 cannot cover BETA. | ₹1,592.50 |

The default mode is `serial`. Optionally supply `--mode serial`. The starting cash is ₹1,00,000 unless you provide `--cash-paise` as a nonnegative whole number. Amounts in the CLI and CSV columns ending in `_p` are in paise. Divide by 100 for rupees.

### Strategy and ledger

1. Use the first three completed bars per symbol for warm-up. After that, require a close strictly above all three previous closes and the current open, with volume of at least 500. A new entry also requires two more scheduled opens.
2. Reserve ten shares at the signal price, subject to a ₹20,000 entry cap. Resolve competing signals in ascending symbol order. BUY means a request, which the account can reject.
3. At the next open, settle exits first. Release each entry reservation once and check the actual cost against both the cap and cash available after protecting other reservations. Fill in full or reject. Fees and slippage are zero.
4. At the close of the holding bar, issue SELL for the following open. Reconcile portfolio value at every close. A successful run finishes with no positions, pending orders or reserved cash.

Use `--strategy breakout` (default) or `--strategy robust31` with any replay mode. Robust 31 additionally requires the current close to exceed the median of the prior 31 closes plus twice their median absolute deviation. The first 31 bars cannot trigger an entry. The optional `robust_ok` column records the filter, and the extra strategy setting in config.csv prevents cross-strategy speed comparisons.

### Offline signals and independent portfolios

```sh
./build/paralleltrade simulate --input viewer/samples/day.csv --strategy robust31 --mode serial --output runs/robust-base
./build/paralleltrade simulate --input viewer/samples/day.csv --strategy robust31 --mode precompute --workers 4 --output runs/robust-four
./build/paralleltrade compare --reference runs/robust-base --candidate runs/robust-four
./build/paralleltrade batch --input fixtures/burst500.csv --balances-paise 1000000,2000000,3000000,4000000 --workers 4 > portfolios.csv
```

Batch emits one CSV row per balance in input order. Every account uses the same selected strategy and a serial inner simulation. Duplicate balances are allowed. Workers are capped at the number of accounts. The shared batch_ns is elapsed wall time for the entire batch. Count it once. Use one worker for the sequential baseline. The CLI supports 1–256 workers, with two by default. Batch summaries omit task traces. To export an individual account's complete history use simulate with its cash amount and the same strategy.

Precompute records one trace range per minute. Its latency measures time from the start of the offline run until each decision is final. Independent holds can finish out of order. Other modes measure from admission of the current minute. Compare total time across these modes. The optional --budget-mib limit applies separately to the offline signal allowance (one Checks size per bar), trace buffer and batch decision storage. It is not a total process memory limit. The batch API retains full result histories until it returns. Split very large account lists into smaller batches.

### Inspect the results

| File | What to look for |
|---|---|
| [decisions.csv](../fixtures/expected/default/decisions.csv) | Prior closes from oldest to newest, three checks, signal and reason. Blank history and breakout fields during warm-up indicate unavailable data. |
| [ledger.csv](../fixtures/expected/contention/ledger.csv) | Follow a trade ID through reservations, rejections, releases, fills and scheduled exits. Sequence resolves events with the same timestamp. |
| [trades.csv](../fixtures/expected/default/trades.csv) | One row per completed round trip with actual fills and realized P&L. |
| [portfolio.csv](../fixtures/expected/default/portfolio.csv) | Each close before the next open. Value includes cash, including reservations once, and positions marked at the close. Pending orders include scheduled exits. |
| [config.csv](../fixtures/expected/default/config.csv) | Session size, mode, initial cash and strategy rules. |

The simulator writes to a sibling directory ending in `.partial` before publishing the finished directory. Existing run folders are preserved. If a write fails, use a new output name and treat any partial directory as incomplete.

See [the single-portfolio breakout benchmark](BREAKOUT.md) for the 500-symbol full-day example and measured results.

## Compare parallel runs with serial

Choose a fresh output directory for each command. In the following example both stocks qualify for a purchase and only one can be funded. Every mode should fill ALPHA, reject BETA and end at ₹1,592.50.

```sh
for mode in serial pool partition dag adaptive precompute; do
  ./build/paralleltrade simulate --mode "$mode" --input fixtures/competing_cash.csv \
    --cash-paise 160000 --output "runs/$mode"
done
./build/paralleltrade compare --reference runs/serial --candidate runs/pool --output runs/pool-check.txt
./build/paralleltrade compare --reference runs/serial --candidate runs/partition
./build/paralleltrade compare --reference runs/serial --candidate runs/dag --output runs/dag/comparison.txt
./build/paralleltrade compare --reference runs/serial --candidate runs/adaptive
./build/paralleltrade compare --reference runs/serial --candidate runs/precompute
```

| Mode | How jobs are assigned |
|---|---|
| `serial` | The coordinator evaluates every stock in order. |
| `pool` | Workers share a bounded FIFO queue with one job per stock per minute. |
| `partition` | Each worker owns a fixed contiguous interval of sorted symbols. Each active worker receives one job covering its stocks per minute. |
| `dag` | Each stock has five dependent tasks. Workers run ready price and volume checks and join their results before account updates. |
| `precompute` | Workers claim contiguous time blocks dynamically. Requires unpaced data. Workers finalize independent holds while the coordinator commits completed blocks in time order. |
| `adaptive` | Estimates work per symbol and chooses local evaluation, batches or the dependency graph. Idle workers may steal queued tasks. |

Parallel modes default to two workers. Set `--workers N` from 1 to 256. Precompute caps active workers at the number of minutes and bypasses the queues. For queued modes the default `--queue-capacity 4096` limits the total number of queued jobs across all queues. The producer waits for space when the queue is full. Running jobs are tracked separately. Workers read the current bar and history and write to distinct slots. The coordinator waits for every result before applying orders or advancing history.

The comparison command checks the simulation settings and a fingerprint of validated input, then compares decisions, ledger, trades and portfolio in that order. A mismatch reports the file, one-based data row, field, expected value and actual value. The fingerprint detects accidental input changes. It is not a security checksum. Use two runs produced by the current build. The earlier Phase 2 fixtures contain only the five reference CSVs.

### Inspect a dependency graph

```sh
./build/paralleltrade simulate --mode dag --workers 3 --queue-capacity 1 --trace \
  --input fixtures/two_symbols.csv --output runs/dag-trace
./build/paralleltrade compare --reference runs/default --candidate runs/dag-trace \
  --output runs/dag-trace/comparison.txt
python3 tools/inspect_dag.py runs/dag-trace --decision 7
```

Use the `runs/default` serial simulation created above. To explore a prebuilt example without compiling, run `python3 tools/inspect_dag.py docs/evidence/phase4/valid --decision 7`. The [trace guide](PHASE4.md) explains task IDs, worker CPU measurements, and the valid, mismatched and incomplete examples.

### Measurements and traces

```sh
./build/paralleltrade simulate --mode pool --workers 2 --queue-capacity 1 --trace \
  --input fixtures/two_symbols.csv --output runs/trace
python3 tools/benchmark.py --output runs/benchmark --modes pool partition dag adaptive --repeats 3
```

- `metrics.csv` includes elapsed time, latency percentiles, bars per second, CPU usage, peak memory and producer waits. Unsupported resource measurements are blank. The [benchmark report](PHASE3.md) explains the measurement windows.
- `--trace` adds `trace.csv`. Times are nanoseconds from replay start. Worker and group indices start at zero. A row covers `count` stocks beginning at `symbol_index` in steps of `stride`. Queue depth is measured at submission. Local work has blank enqueue and queue wait fields. Trace rows follow stable task IDs. Sort by start time to inspect execution. The worker summary records task counts and CPU time. DAG runs also include the task graph.
- `status.txt` indicates completion. Ctrl+C requests cancellation at a safe boundary. The engine joins the workers before releasing their input and leaves the failed directory marked incomplete. Start again in a fresh directory.
- The benchmark requires Python 3 and a CMake Release build. It generates synthetic data locally, saves every run, and publishes `summary.csv` only after comparisons pass. Allow about 2 GiB for the three-repetition command above. See the [pool and partition results](evidence/phase3/summary.csv) and [DAG results](evidence/phase4/summary.csv) for separate benchmark campaigns.

## Validate against a known session

By default the program infers the symbol set from the entire file and the minute range from the first and last timestamps. It detects missing bars inside that range. For data with a known schedule, supply the expected symbols and boundaries to detect a missing stock or missing minutes at either end.

```sh
./build/paralleltrade validate --input fixtures/two_symbols.csv \
  --symbols ALPHA,BETA --start 2026-12-15T09:15:00+05:30 --minutes 6
```

The validate, replay and simulate commands support the same input validation options. Use `--start` and `--minutes` together. The count includes the starting minute. A session can end at midnight. The loader budgets 512 bytes per row by default for its temporary indexes and packed output. Use `--budget-mib N` to change the default 512 MiB planning budget. Actual process memory depends on the platform and allocator.

## CSV contract

The [sample file](../fixtures/two_symbols.csv) is copied from the [original guide](source/README.md). Use this exact header and plain, unquoted comma-separated fields.

```csv
start_ist,symbol,open_p,high_p,low_p,close_p,volume
2026-12-15T09:15:00+05:30,ALPHA,9950,10020,9930,10000,610
```

- Supply one row per minute and symbol on a single IST date. Minutes must be contiguous. The input may be unsorted. The loader accepts LF and CRLF endings and limits each line to 4096 bytes excluding the line ending.
- Timestamps use a valid calendar date and the exact form `YYYY-MM-DDTHH:MM:00+05:30`. The engine treats the timestamp as the start of the bar.
- Symbols are case-sensitive, with 1–64 ASCII letters, digits or the characters `._-&`. IDs follow ascending symbol order for the whole session.
- Prices are positive integers in paise. Open and close must lie within the low and high. Volume is a nonnegative integer. All five values must fit signed 64-bit integers.
- The entire input must pass validation before replay emits any output. An invalid row reports its line and reason. A missing row is identified by the affected minute and symbol or the gap in the schedule.

## Reading the event stream

Each minute opens all symbols in order, then closes all symbols one minute later. At the same timestamp, the previous minute's CLOSE events precede the new OPEN events. OPEN carries just the opening price. The four remaining numeric fields stay empty until CLOSE.

```csv
2026-12-15T09:19:00+05:30,CLOSE,ALPHA,10050,10240,10020,10200,540
2026-12-15T09:19:00+05:30,CLOSE,BETA,15050,15240,15020,15200,499
2026-12-15T09:19:00+05:30,OPEN,ALPHA,10225,,,,
2026-12-15T09:19:00+05:30,OPEN,BETA,15225,,,,
```

See the [project documentation](../README.md) for the dashboard quick start and the [verification record](../MEMORY.md) for test results.
