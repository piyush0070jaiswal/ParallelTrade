# ParallelTrade · Development rules

**Working agreement for the developer and coding assistants · v1.0**  
[Start here](README.md) · [Current state](MEMORY.md) · [Milestones](phase.md)

## Before editing

1. Read the current checkpoint in [MEMORY.md](MEMORY.md) and select the next incomplete item in [phase.md](phase.md).
2. Identify the requirement in [PRD.md](PRD.md) and its matching test in [DESIGN.md](DESIGN.md). Inspect relevant code and existing tests before changing them.
3. State the expected input, output and failure case. Write a small failing test or a reproducible benchmark first.
4. Keep changes focused. If the project owner changes the scope, update the affected requirements, design and memory together.

## Trading and time rules

- Keep version one offline and paper-only. No live order endpoints, credentials or real account actions are needed.
- Use synthetic or authorized historical data. Label each dataset and keep restricted inputs out of public repositories.
- Only expose open prices at the open event and completed bars at the close event. Keep the current close outside the three previous closes.
- Process the previous close before the next open when timestamps coincide. Apply due exits before new fills. Resolve same-phase ties by ascending symbol.
- Use checked integer paise for money. Include reservations when checking funds. Recheck actual fill cost and release each reservation once.
- Reject duplicate logical orders. Never fill on missing data or silently carry an unfinished position into a successful session.
- Document execution assumptions with each result. A faster simulation alone provides no evidence of a profitable strategy.

## Concurrency rules

- Keep the strategy calculations identical in every mode. An optimization may change execution order only where dependencies permit.
- Only the coordinator mutates the portfolio and rolling histories. Workers read immutable snapshots and publish to uniquely assigned slots.
- Declare prerequisites. Reject invalid graphs before processing. Schedule each node at most once and join all required inputs before consumption.
- Use bounded queues and reusable workers. Never launch one operating-system thread per market update.
- Protect shared state with explicit ownership or synchronization. Do not hold a queue mutex while evaluating a strategy, writing files or waiting on another queue.
- Queue saturation must have a tested escape path. A worker producing child jobs must never block waiting for its own saturated pool.
- Propagate errors and cancellation to all waiting threads. Join workers before reusing or releasing data. Keep a timeout on concurrency tests.
- Prefer an understandable synchronized implementation first. Add lock-free structures only with profiler evidence and tests for the intended memory ordering.

## Review and measurement rules

1. Keep a serial reference and independently checked fixtures. Never regenerate expected results solely to make a failing test pass.
2. Compare every ordered decision and ledger record. Exclude timings and worker IDs. Preserve a first-difference report and flag any mismatch.
3. Measure release builds under matched settings. Use monotonic clocks for timings and simulated timestamps for market logic.
4. Separate normal workloads, accelerated replay and artificial CPU stress. Record seeds, worker counts, compiler flags, CPU, input hash and run status.
5. Keep debug traces, sanitizers and rendering outside the main benchmark. Run ThreadSanitizer separately from AddressSanitizer where supported. Record any unavailable checks.
6. Report sample counts and slower outcomes. Mark untested values as estimates. Keep failed or incomplete runs out of speedup rankings.
7. Use a new output directory per run. Exclude credentials, local builds and bulk raw outputs from source control. Retain small authorized fixtures and reproducibility instructions.

## Proposed local checks

After M1 supplies the build target, run the following from the repository root. These commands are a target workflow until the code exists.

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure --timeout 30
./build/paralleltrade validate --input fixtures/two_symbols.csv
```

After M3, compare serial output against each available concurrent mode. Use the proposed commands in [DESIGN.md](DESIGN.md), choosing a fresh output directory each time. Keep larger benchmark campaigns separate from the short test suite.

## When a comparison fails

| Symptom | First investigation |
|---|---|
| First mismatch is a feature | Compare input snapshots, history order and prerequisite completion |
| Same features, different trade | Check tie-breaking, reservation lifetime and actual-cost recheck |
| Program stalls with one worker | Examine nested queue submission, completion counting and cancellation predicates |
| Parallel run is slower | Measure dispatch overhead, batch size, waiting at the group barrier and tracing costs |
| Memory grows between runs | Inspect retained records, duplicate keys, task references and joined workers |

## Before marking work complete

- [ ] The selected requirement has a passing test and an identified artifact or test command.
- [ ] Relevant malformed-input, cancellation or race cases have been checked.
- [ ] New execution modes match the reference on the guide fixture and competing-cash variant.
- [ ] The change leaves the simulation contract intact or records a deliberate version change.
- [ ] Measured results, pending checks, blockers and the next small action are recorded in [MEMORY.md](MEMORY.md).
- [ ] The phase tracker reflects completed work only. No planned feature is described as implemented without evidence.
