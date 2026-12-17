# ParallelTrade · Current checkpoint

**Phases 1–6 complete** · R01–R10 implemented · 17 December 2026

The [original project memory](docs/source/MEMORY.md) records the design decisions. This file tracks implementation. See [command-line guide](docs/CLI.md) for the build and command-line examples and [ROADMAP](ROADMAP.md) for the six phases.

## Phase 6 · Connected dashboard

Launch `python3 dashboard.py` from the project root. The Python service passes bar data and settings to C++ and returns verified runs. React reads the result and links each decision to the ledger, portfolio history and worker timeline. Directly opening the HTML supports saved runs only.

The [final report](docs/PHASE6.md) records all 75 matched runs across paced, burst and CPU stress workloads. The release and memory checks each passed 54 tests, and the thread checks passed 30. A 500-symbol, 375-minute upload completed in the connected dashboard. No broker integration or live orders.

## Phase 5 · Adaptive scheduling and viewer

The [Phase 5 report](docs/PHASE5.md) documents the adaptive thresholds, pilot and evaluation seeds, transfer evidence and import checks. The [dashboard](viewer/index.html) runs offline. All 75 evaluation runs matched. Serial remained fastest at each size. At 500 symbols the adaptive median was 61.498 ms against 45.422 ms serial.

Release and memory-safety builds passed 54 tests each. ThreadSanitizer passed 30. All five modes matched in 50 randomized sessions. The dashboard passed offline tests at three viewport widths. Keep controlled estimates, traces and invalid runs outside measured speedups.

## Phase 4 · Task dependencies

The [DAG scheduler and verification report](docs/PHASE4.md) cover R06. Run `python3 tools/inspect_dag.py docs/evidence/phase4/valid --decision 7` to follow ALPHA. Replay timing is separate from diagnostic tracing. All 48 benchmark runs matched serial, and the 50-session independent check passed in all four modes. The four-worker DAG was slower than serial at all three input sizes.

Release and memory-safety builds each passed 43 tests. ThreadSanitizer passed 19 tests. Use the updated commands below to reproduce those checks. Phase 5 can read schema 2 exports from `docs/evidence/phase4/`. The mismatch example is deliberately altered and the incomplete example is an overflow rejection.

## Phase 3 · Parallel replay

The fixed FIFO pool and stable stock partitions use the same strategy, rolling histories and ordered account commits as serial. The [benchmark and verification report](docs/PHASE3.md) includes workload definitions, 147 verified runs and the initial pilot. Serial was fastest at each input size. The Phase 2 fixture files are unchanged.

All 34 release tests, 34 address and undefined behavior tests, and 10 dedicated ThreadSanitizer tests passed. The Phase 3 cross-check compared the first three modes. Run the commands below separately from benchmarks.

```sh
cmake -S . -B work/tsan -DCMAKE_BUILD_TYPE=Debug \
  -DCMAKE_CXX_FLAGS="-fsanitize=thread -fno-omit-frame-pointer -fno-pie" \
  -DCMAKE_EXE_LINKER_FLAGS="-no-pie"
cmake --build work/tsan --target parallel_tests dag_tests adaptive_tests --parallel
TSAN_OPTIONS=halt_on_error=1 ctest --test-dir work/tsan -R '^(pool|partition|dag|adaptive)_' --output-on-failure
```

## Phase 2 · Serial paper trading

- ALPHA reserved 102000 paise, paid 102250 and received 101500. Realized P&L was −750 paise. The standard replay ended at 9999250 paise and the competing-cash replay at 159250 paise. Both ended flat. The program checked the value of the portfolio against realized and unrealized P&L after every group.
- [Release](docs/evidence/phase2-release.txt) and [sanitizer](docs/evidence/phase2-sanitizers.txt) builds each passed 23 tests. Tests include changing future bars, boundary prices, exit priority, gap rejections, duplicate keys, overflow, reentry, the session cutoff, deterministic CSVs and protection of previous results.
- Checked the [two reference runs](fixtures/expected/) against the example amounts and event order. The CLI test compares all five CSVs byte for byte. The additional independent check with seed 317 matched 25,331 decisions, 1,322 round trips and 1,641 rejections across 50 synthetic sessions. Run `python3 tests/check_random.py` after the release build to repeat it.
- The phase is serial and offline. No timing or parallel speedup claims are made.

## Phase 1 · Session replay

- The fixture matches the supplied CSV exactly. Validation reports 12 rows, six one-minute groups and two symbols. Two independent replay invocations produced identical [event CSV](docs/evidence/events.csv) files. A separate check against the source rows verified every field of all 24 events.
- The duplicate at the end of the CLI test input returned status 1, identified line 14 and produced zero bytes of standard output. Tests also cover invalid timestamps and numeric values, missing minutes and symbols, invalid bars, resource limits, out-of-order input and equal-time event order.
- A generated reverse-ordered session of 500 symbols over 375 minutes produced 187,500 open and 187,500 close callbacks. This was a correctness check. No performance comparison has been run.
- GCC 14.2 and CMake 3.31.10 passed all 13 CTest cases in [Release](docs/evidence/release.txt) and [Debug with AddressSanitizer and UndefinedBehaviorSanitizer](docs/evidence/sanitizers.txt).

## Reproduce the checks

Run the [release build](docs/CLI.md#build-and-run) first. Use the same shell from the project directory.

```sh
./build/paralleltrade replay --input fixtures/two_symbols.csv > build/repeated.csv
cmp docs/evidence/events.csv build/repeated.csv
cmake -S . -B work/checks -DCMAKE_BUILD_TYPE=Debug \
  -DCMAKE_CXX_FLAGS="-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -fno-pie -D_GLIBCXX_ASSERTIONS" \
  -DCMAKE_EXE_LINKER_FLAGS="-no-pie"
cmake --build work/checks --parallel
ctest --test-dir work/checks --output-on-failure --timeout 30
```

## Remaining limitations

The original DESIGN.md was unavailable. The experiments use synthetic prices. Use the timing results only for the recorded machine and workloads.
