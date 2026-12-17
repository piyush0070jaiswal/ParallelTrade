# Phase 5 · Adaptive scheduling and offline inspection

Open [the dashboard](../viewer/index.html) in a modern browser. All examples, code, styles and fonts are bundled. The initial 375-minute replay uses eight synthetic symbols. Its ₹427.40 gain is a test outcome. It says nothing about future returns.

## Follow a decision

1. Pick **ALPHA & BETA** in the run menu. ALPHA's 09:19 BUY follows closes of ₹100.00, ₹101.00 and ₹100.50. Its ₹102.00 close exceeds the prior maximum and its open. Volume 540 passes the 500 minimum.
2. Follow order 1 through the ₹1,020 reservation, release, ₹102.25 fill and ₹101.50 exit. Ten shares lose ₹7.50. The last cash balance is ₹99,992.50.
3. Select BETA at 09:19 with a click or Enter. Volume 499 fails the threshold. Select **View task execution** to see the prerequisites and workers for its five checks.
4. Select **Signal mismatch**. Record 7 contains HOLD where the serial result has BUY. **Interrupted run** shows an overflow error. Neither example qualifies for performance comparisons.
5. **Performance** separates the current run's measurements from the five-mode benchmark. Switch the symbol count and choose time, throughput or P99. The demo benchmark uses a different synthetic input from the trading chart.

## Import your own runs

Choose **Import run** and select one engine output folder or a parent with multiple outputs. The viewer accepts schema 2 results and reads the selected files in memory. Use an untraced serial reference with precisely the same input and simulation settings. You can import it separately in either order. Reloading clears imports. The current limit is 128 MiB of recognized files per selection. Use smaller sets for large traces.

The viewer checks completion, manifest counts, file shape, configuration, input fingerprint and ordered business records. A saved MATCH message alone cannot verify a candidate. Imported and bundled references stay separate. Missing references, mismatches, partial data, traces and cost overrides cannot supply speedups. Repeated imports of one run ID count once. Compare runs from the same hardware and build. The CSV metadata cannot certify their provenance.

The engine works without Node.js. To change the viewer, use Node.js 22 or newer and run `npm ci` then `npm run build` in `viewer/`. The build reads the saved examples and summary. See the [third-party licenses](../viewer/THIRD_PARTY_LICENSES.txt). To generate fresh examples alongside the originals, use `python3 tools/demo.py --output work/new-examples` from the project root. Trace timings and worker assignments will vary.

## How the scheduler decides

Run the following from the project root after the [release build](CLI.md#build-and-run).

```sh
./build/paralleltrade simulate --input fixtures/two_symbols.csv --output runs/reference5
./build/paralleltrade simulate --input fixtures/two_symbols.csv --output runs/adaptive5 \
  --mode adaptive --workers 4 --queue-capacity 8 --trace
./build/paralleltrade compare --reference runs/reference5 --candidate runs/adaptive5
```

Before timing, adaptive mode measures 15 empty dispatch round trips and uses their median. The first group normally runs on the coordinator. After each group, the estimator sums execution durations across jobs and divides by the symbol count. After the first sample it weights the previous estimate at 75% and the new observation at 25%. Execution durations exclude queue waits but can include operating system preemption.

| Condition in priority order | Work submitted |
|---|---|
| One worker, no estimate or total predicted cost at most twice dispatch | Evaluate locally in one coordinator job |
| Per-symbol estimate at least eight times dispatch | Use the same five-node graph as DAG mode per symbol |
| Remaining work | Target two dispatch costs per batch, capped at four jobs per worker and one job per symbol |

These thresholds are heuristics. Each worker takes the front of its own queue. When stealing is enabled, an idle worker can take a ready job from the back of another queue. The total number of waiting jobs across queues is bounded. Workers execute ready children locally if a queue would overflow. The coordinator still performs all accounting in sorted symbol order.

- `policy.csv` records one choice, reason, estimate, dispatch cost used, observation, job count, peak queue depth, victim probes and steals per group.
- `metrics.csv` records the actual calibration and aggregate counts. `--estimate-ns` and `--dispatch-ns` override predictions for controlled experiments. They do not add artificial work. `--stealing off` disables transfers.
- With `--trace`, `trace.csv` records the original queue owner, receiving worker and transfer time for each successful steal. Times start at replay admission. For adaptive runs, the last row of `workers.csv` has the coordinator's ID equal to the worker count. A batch covers symbol indices starting at `symbol_index` in steps of `stride`. Split runs also export `graph.csv`.

## Controlled experiment

The [enabled](../viewer/samples/on/policy.csv) and [disabled](../viewer/samples/off/policy.csv) replays used the same 50-symbol, 12-minute input, four workers, capacity 4,096 and estimates of 6,000 ns per symbol and 10,000 ns per dispatch. Each minute had 15 batches because 50 × 6,000 ÷ 20,000 = 15. Both matched all 600 serial decisions. Enabling stealing produced 101 transfers in 182 probes. Disabling it produced zero probes and transfers. These single diagnostic traces cannot establish a speedup.

In [the enabled trace](../viewer/samples/on/trace.csv), task 1 covered symbols 0, 15, 30 and 45. Worker 2 stole it from queue 0 at 107,788 ns and began execution at 107,958 ns. The [split example](../viewer/samples/split/policy.csv) raises the estimate to 100,000 ns, exceeding the 80,000 ns split threshold. The test suite separately delays one symbol and checks redistribution. A second test slows only the first group and checks the learned switch from local to split.

## Timing evidence

The [pilot](evidence/phase5/tuning.csv) used seed 317 and 60 minutes. The independent evaluation used seed 919 and 375 minutes. All 75 evaluation processes passed serial comparison. The table shows median replay time in milliseconds over five repetitions. Each parallel mode used four workers. Timing excludes input loading, calibration, tracing, export and rendering.

| Symbols | Serial | Pool | Partition | DAG | Adaptive | Adaptive speedup |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.066 | 54.494 | 24.027 | 49.517 | 0.259 | 0.253× |
| 50 | 3.288 | 43.921 | 110.788 | 151.050 | 4.017 | 0.818× |
| 500 | 45.422 | 213.184 | 201.470 | 417.727 | 61.498 | 0.739× |

Serial had the lowest median at each size. Across the five 500-symbol trials, adaptive kept 1,866 of 1,875 groups local and batched nine. The small strategy rarely justified the cost of dispatch. These results apply to this machine and workload. The CPU stress study remains in Phase 6.

```sh
python3 tools/benchmark.py --output work/tuning --minutes 60 --repeats 1 --seed 317 --workers 4 --modes adaptive
python3 tools/benchmark.py --output work/evaluation --minutes 375 --repeats 5 --seed 919 --workers 4
python3 tests/check_random.py
python3 tests/check_viewer.py
```

The browser test requires Python Playwright and Chromium. It loads the HTML in an offline page and exercises folder import, keyboard selection, invalid comparisons and three viewport widths. The standard C++ tests have no browser dependency.

[Environment](evidence/phase5/environment.json) · [Raw measurements](evidence/phase5/measurements.csv) · [Summary](evidence/phase5/summary.csv) · [Release tests](evidence/phase5-release.txt) · [Address and undefined behavior checks](evidence/phase5-sanitizers.txt) · [Thread checks](evidence/phase5-tsan.txt) · [Randomized sessions](evidence/phase5-random.txt) · [Browser tests](evidence/phase5-viewer.txt)
