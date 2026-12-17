# ParallelTrade · Project memory

**Last updated 16 December 2026 · Documentation v1.0**  
[Start here](README.md) · [Phase tracker](phase.md) · [Development rules](rule.md)

## Read this at the start of a session

| Item | Current state |
|---|---|
| Chosen direction | Option C. Build a dependency-aware scheduler for intraday processing. It can exploit independent tasks and separate stocks. |
| Current checkpoint | Planning documents prepared. Engine implementation has not started. |
| Next action | M1. Extract the two-symbol CSV from the guide, create the build target and test six ordered time groups. |
| Evidence available | Hand-checkable synthetic fixture and expected outcomes in [README.md](README.md). No C++ performance or correctness results yet. |
| Main constraint | One developer should be able to reproduce a comparison offline on a single multicore machine. |
| Largest uncertainty | Whether splitting indicator work saves enough time to cover scheduling and synchronization. |
| Success condition | Identical decisions and accounting across modes, with reproducible latency and throughput measurements. |

The user selected adaptive scheduling. The language, simulation rules, session model, durations and benchmark settings below are proposed implementation defaults. Record a revision here if a default changes.

## Decision record

| ID | Decision | Reason | Revisit when |
|---|---|---|---|
| D01 | Use C++20, CMake and CTest | One compiled engine and a small repeatable build | The target machine lacks supported tools |
| D02 | Begin with local CSV and paper orders | Repeatable experiments with no credentials or external calls | A separate feed adapter is requested |
| D03 | Keep a serial reference permanently | Detect incorrect parallel decisions and quantify overhead | Always retain a reference, even after optimization |
| D04 | Commit portfolio effects through one owner | A worker race must never decide which order gets cash | Ledger time dominates measured latency |
| D05 | Process one time group at a time | Prevent history leakage and simplify deterministic commits | Evidence shows the group barrier dominates latency |
| D06 | Store money as integer paise | Preserve cash equality across runs | A new instrument needs finer pricing |
| D07 | Use a declared task graph | Dependencies remain reviewable and testable | A new strategy needs richer branching |
| D08 | Defer networking, live execution, AI and database services | Keep the first experiment focused on scheduling | Separate scope and requirements are agreed |
| D09 | Use local result files and an offline viewer | Separate rendering costs from engine timings | Interactive live monitoring becomes a goal |

## Reference values to preserve

- The guide uses synthetic ALPHA and BETA. The earlier ACC walkthrough was an illustration. Do not merge real and synthetic observations in reports.
- Start with 10000000 paise. Entry cap is 2000000 paise, quantity is ten, and the volume threshold is inclusive at 500.
- With the default fixture, reserve 102000 paise, buy for 102250 and sell for 101500. Final cash is 9999250 paise.
- With BETA volume changed to 500 and initial cash set to 160000 paise, ALPHA wins the tie. Final cash is 159250 paise.
- The earlier speedup numbers were hypothetical. No target ratio, execution time or profit is an observed result.

## Runtime memory plan

This section is for implementing the C++ engine. All sizes are planning assumptions until measured with the actual build.

| Object | Owner | Lifetime and limit |
|---|---|---|
| Parsed bars and symbol dictionary | Replay loader | One preloaded session. Intern symbols into integer IDs. Reject inputs above the configured budget before allocating. |
| Close history | Coordinator | Three previous prices per symbol, reused as a circular buffer |
| Snapshots and results | Group coordinator | One slot per symbol. Allocate up front. Reuse only after completion or cancellation and join. |
| Graph template | Graph compiler | Immutable for one run. Cap at 64 nodes per strategy initially. |
| Node counters and intermediate features | Scheduler | Per active group. Reset before reuse. Each output has one writer. |
| Work queues | Scheduler | Start with 4096 shared slots or 1024 per worker for local deques. Record the configured sizes. |
| Temporary work and timers | Each worker | Reusable scratch space and per-worker counters. Merge outside the timed path where practical. |
| Pending orders and positions | Ledger | At most one active entry or position per symbol. Retain duplicate protection for the session. |
| Logs and timing samples | Run writer | Preallocate to a checked limit. Flush after timing. Trace mode can use a smaller input. Reject an oversized run explicitly. |

### Worked estimate

For a proposed stress fixture of 500 symbols × 375 groups, there are 187,500 bars. If a packed in-memory bar uses 64 bytes, bars alone need 12,000,000 bytes, about 11.44 MiB. Three 64-bit closes per symbol need 12,000 bytes before indexing. A 64-bit latency sample per bar adds 1,500,000 bytes. With eight workers, 1024 local queue slots each and 32-byte job descriptors, local queue storage adds 262,144 bytes.

These examples exclude alignment, result records, thread stacks, duplicate keys, graph state, container capacity and allocator overhead. Log actual type sizes and peak resident memory. Set a configurable initial application allocation budget of 512 MiB. That budget is for planned buffers and is separate from the operating system's resident-memory reading.

### Cleanup and investigation

Stop intake, wake sleeping workers, request cancellation, join every worker, then release snapshots, queues and the ledger. Retain only the diagnostic output. If memory grows over repeated sessions, inspect log retention, queued jobs, duplicate-key sets and worker-local buffers before increasing capacity.

## Questions to answer through experiments

| Question | Evidence needed | When |
|---|---|---|
| How many workers should be used on the demo laptop? | CPU details and 1, 2, 4 and available-core measurements | M3 |
| What does a queue dispatch cost? | Median empty-job dispatch and completion time at each worker count | M5 |
| When should a graph be split? | Performance versus task cost, burst size and queue occupancy | M5 |
| Does work stealing help? | Matched adaptive runs with stealing enabled and disabled | M5–M6 |
| Does the viewer bias timings? | Confirm it reads saved artifacts after the engine exits | M6 |

## End-of-session update template

Copy this block for each meaningful checkpoint. Replace the current status at the top and retain earlier decisions below.

```text
Date and milestone
Change and reason
Files or commit
Test command and observed result
Benchmark run ID and machine, if applicable
Failure or unresolved question
Next smallest action
```

### 16 December 2026 · Planning

The project direction is settled. The first implementation step is the replay parser. There is no implementation evidence to record yet.
