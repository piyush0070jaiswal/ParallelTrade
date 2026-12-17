# Phase 6 · Run the C++ simulator from the dashboard

## Quick start

From the extracted `trading` folder, run `python3 dashboard.py` or `py dashboard.py` on Windows. Wait for the ready message and open [the local dashboard](http://127.0.0.1:3000/). The launcher builds the C++20 engine in Release mode. It requires Python 3.10+, CMake 3.20+ and a C++20 toolchain with chrono formatting. The bundled React app requires no Node.js installation. Press Ctrl+C to stop the server. If port 3000 is busy, use `--port 3100` and the address printed by the launcher.

1. Select **Run simulation**. Drop a CSV, choose a file or pick **Use a sample → Competing cash**. The sample sets starting cash to ₹1,600. Use **DAG** to see all five tasks for a decision.
2. Set the starting balance in rupees. Choose workers, queue capacity, comparison and tracing. **Start simulation** sends the bars to the engine. The engine always checks the selected mode against an untraced serial reference. Comparing all modes adds the other scheduling policies. Task tracing runs in a separate process.
3. In **Trading results**, open **Rejected** to see why BETA could not reserve the cash. ALPHA entered at ₹102.25 and exited at ₹101.50. The final portfolio is ₹1,592.50. Open **Portfolio history** and select a minute to see the account at the close and inspect that minute's decisions.
4. In **Task execution**, choose a segment or task button to inspect its queue, duration, inputs and predecessors. Transfer links select the first decision in the stolen job. The timeline begins with the earliest enqueue or local execution for the selection. The table's start offsets use the first execution start. CPU shares use measured task CPU time for the whole session. **Stealing on** and **500-symbol burst** are bundled examples.
5. Open **Performance** for the untraced measurements. Each uploaded session runs once per mode. Select a demo to view the repeated experiments below. Single-run ratios on tiny files are noisy.
6. Choose **Save results** before refreshing or running another session. The ZIP contains the normalized `market.csv`, all engine outputs, comparisons and any requested trace. Extract it and use **Import run** on the parent folder or on individual run folders. For large archives, import the reference and candidates separately. The folder import limit is 128 MiB per selection.

Opening [index.html](../viewer/index.html) as a file supports reviewing saved data without the server. Uploading a new session requires the running dashboard service.

## CSV contract

Use UTF-8, a header and one contiguous day of one-minute OHLCV bars. Include each symbol exactly once in each minute. Unordered records are accepted. Prices must be positive, high and low must include both open and close, and volume must be a nonnegative integer. The web adapter accepts both forms below. Header order can vary. The CLI uses the first form in its exact column order.

**Integer paise with explicit IST offset** · [Downloadable example](../fixtures/two_symbols.csv)

```csv
start_ist,symbol,open_p,high_p,low_p,close_p,volume
2026-12-15T09:15:00+05:30,ALPHA,9950,10020,9930,10000,610
```

**Rupees with up to two decimals** · Times without an offset are interpreted in IST.

```csv
timestamp,symbol,open,high,low,close,volume
2026-12-15 09:15,ALPHA,99.50,100.20,99.30,100.00,610
```

The web service accepts up to 20 MiB and 200,000 bars, 1–64 workers and a total queue capacity of 1–65,536. DAG traces are capped at 50,000 bars because they generate five tasks per bar. Turn off tracing for a larger DAG run. Only one batch runs at a time. Each engine invocation has a 60-second timeout. A malformed file fails with a diagnostic. No partial results replace the displayed session. An interrupted browser connection can leave the batch processing until completion or timeout.

## Architecture and privacy

React posts CSV bytes to the same origin at `/api/simulate`. The [Python standard library adapter](../dashboard.py) validates settings and converts INR prices to integer paise using decimal digits. It launches the local C++ executable with fixed argument names, uses no shell, and never uses the upload filename as a path. The C++ engine validates all bars and performs all simulation, accounting, timing and comparison. Only after the comparison command succeeds does the adapter return a results ZIP. The dashboard shares the verified business records in memory across modes, keeping each mode's own measurements.

The local service binds to the loopback address by default. The cloud preview runs the same service in the owner's cloud workspace. Uploads to that preview are processed there. To keep data on your computer, run the local launcher. The service uses a temporary folder per request and removes it after processing. The results ZIP includes market data, so treat it with the same care as the original file. The service has no broker or live order integration. Keep it behind local access or the authenticated preview.

## Final measurements

Five repetitions per mode, four workers for each parallel policy, queue capacity 4,096, seed 1601, 375 minutes. The first scenario compresses the market clock to one minute group every millisecond. The second submits groups without pacing. The third adds 10,000 deterministic integer iterations per symbol to emulate expensive calculations. This synthetic stress affects neither trading rules nor balances. Each process preloads its input before timing. Pacing is included in wall time. Calibration, I/O, tracing, UI and comparison are excluded. Execution order rotates between repetitions.

| Scenario | Decisions per run | Serial ms | Pool ms | Partition ms | DAG ms | Adaptive ms |
|---|---:|---:|---:|---:|---:|---:|
| Paced, 50 symbols | 18,750 | 374.11 | 374.70 | 374.31 | 374.76 | 374.12 |
| Burst, 500 symbols | 187,500 | 40.33 | 207.85 | 96.68 | 410.08 | 33.29 |
| CPU stress, 50 symbols | 18,750 | 554.08 | 247.70 | 299.54 | 241.62 | 301.50 |

All 75 runs matched. The table reports medians on Linux x86-64 with GCC 14.2, Release optimization, four available cores and 16 GiB effective memory. The paced test mostly measures the release schedule. For the burst, adaptive recorded 1.21× serial speed, P50/P95/P99 of 16.31/50.11/155.85 µs, 5.63 million bars/s, 24.99% CPU, 44.46 MiB peak RSS and 30.28% worker efficiency. It kept 1,871 of 1,875 groups local. The result varies with scheduling noise and differs from the [earlier campaign](PHASE5.md). It does not establish a consistent gain from parallelism. The weakest ratio was DAG at 0.098× on the burst. Its five tiny tasks per symbol added dispatch and synchronization costs. In the artificial CPU test, DAG reached 2.29×.

[All measurements and efficiencies](evidence/phase6/summary.csv) · [Paced data](evidence/phase6/paced-measurements.csv) · [Burst data](evidence/phase6/burst-measurements.csv) · [Stress data](evidence/phase6/stress-measurements.csv)

Raw rows include input SHA-256, manifest fields, comparison messages, CPU and memory denominators, latency sample counts, queue peaks and adaptive counters. The [paced](evidence/phase6/paced-environment.json), [burst](evidence/phase6/burst-environment.json) and [stress](evidence/phase6/stress-environment.json) environment records contain compiler flags, hardware and workload settings.

## Reproduce

Follow the [release build](CLI.md#build-and-run) first. Use fresh output paths. Run benchmark commands separately from tests and other workloads. Allow about 1 GiB for the full campaign.

```sh
python3 tools/benchmark.py --output work/reproduction --sizes 500 --minutes 375 --workers 4 --seed 1601 --repeats 1
python3 tools/evaluate.py work/final-campaign
python3 tests/check_random.py
python3 tests/check_viewer.py
python3 tests/check_dashboard.py
```

The last two checks require Python Playwright and Chromium. The 500-symbol input SHA-256 should be `d1b57650f83558e257bec62f91a1520b89e35f39fe7e2b2795024c720ad5c6df`. Each mode should report 187,500 decisions, 97,566 ledger events and 15,716 completed trades. Expect timing and trace assignments to vary. To rebuild the bundled viewer after editing it, use Node.js 22+ and run `npm ci` followed by `npm run build` inside `viewer/`.

## Acceptance evidence

| PRD | Checked behavior | Evidence |
|---|---|---|
| R01–R03 | Replay validation, prior closes, signal reasons, cash, fills, rejection and final value | [C++ suite](evidence/phase6-release.txt) and [dashboard checks](evidence/phase6-dashboard.txt) |
| R04–R05 | Ordered comparison, deliberate mismatch, pool, partitions and worker counts | [Randomized sessions](evidence/phase6-random.txt) and [mismatch fixture](evidence/phase4/mismatch/comparison.txt) |
| R06–R07 | Graph ordering, local execution, splitting, batching and work transfers | [Graph trace](../viewer/samples/competing_cash/dag-trace/trace.csv) and [adaptive trace](../viewer/samples/on/trace.csv) |
| R08–R09 | Repeated five-mode measurements, imports, portfolio navigation, timelines and CSV upload | [Summary](evidence/phase6/summary.csv), [offline](evidence/phase6-viewer.txt) and [connected](evidence/phase6-dashboard.txt) checks |
| R10 | Bounded pressure, worker failure, cancellation, missing and invalid runs | [Release](evidence/phase6-release.txt), [memory checks](evidence/phase6-sanitizers.txt) and [thread checks](evidence/phase6-tsan.txt) |

The original DESIGN.md was unavailable. The pacing, stress settings and viewer layout are implementation choices. There is no independent mapping to its unspecified T01–T13 definitions.
