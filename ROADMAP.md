# ParallelTrade · Six-phase roadmap

**Status** Phases 1–6 complete · **Estimated duration** 14 weeks · **Working folder** `trading/`

ParallelTrade is an offline C++20 experiment. It asks when parallel scheduling helps process a burst of stock updates while preserving every paper trade. Replay the same session through five modes. Only the scheduler changes. A measured slowdown is a useful result.

**Start all UI work in Phase 5.** By the end of Phase 4, the engine will produce decisions, cash movements, comparison results and task traces. The viewer can then use real saved runs while the adaptive scheduler is developed. The original [phase plan](docs/source/phase.md) puts the viewer in the last phase. This proposal moves its first screens forward and reserves two weeks for final integration and evaluation.

| Phase | Weeks | Demonstrable outcome | PRD coverage |
|---|---|---|---|
| 1. Session replay | 1 | Repeatable input and event order | R01 |
| 2. Serial simulation | 2–3 | An explainable trade and a trusted ledger | R02, R03 |
| 3. Parallel MVP | 4–5 | Three modes with identical results under contention | R04, R05, R10 |
| 4. Dependency scheduling | 6–8 | A fourth mode with a verifiable task trace | R06 |
| 5. Adaptive execution and first UI | 9–12 | All five modes and a working offline run inspector | R07, R09 |
| 6. Dashboard completion and evaluation | 13–14 | A reproducible comparison and final demonstration | R08, R09, R01–R10 regression checks |

## Three outputs from every execution mode

The [output specification](docs/OUTPUTS.md) maps the supplied diagram to the engine and local storage. Every mode produces trading records and performance measurements. Detailed task events come from separate traced replays so tracing does not bias benchmark results.

| Output | First recorded | Dashboard use |
|---|---|---|
| Trading results | Phase 2 | Follow signals through fills or rejections and inspect P&L and portfolio value. |
| Performance measurements | Phase 3 | Compare sequential and parallel time, latency, throughput, resource utilization, speedup and efficiency. |
| Task execution data | Phases 3–5 | Explain queue waits, task dependencies, workload distribution, scheduling choices and steals. |

## Phase 1 · Validate and replay one session

**Completed.** The [run guide](docs/CLI.md) and [verification record](MEMORY.md) cover the validator, replay command and test suite.

- Set up C++20, CMake and CTest. Extract the [ALPHA/BETA fixture](docs/source/README.md) into `fixtures/two_symbols.csv`.
- Validate the complete CSV before opening the ledger. Check prices, volumes, timestamps, minute continuity, duplicate rows and missing symbols. Give the location and reason for each error.
- Group bars by minute and sort symbols consistently. Process a previous bar's close before the next open when the timestamps match.

**Pass when** two replays produce the same 12 rows in six groups, each ordered ALPHA then BETA. Invalid fixtures must fail before trading begins.

## Phase 2 · Establish the serial reference

**Completed.** See the [simulation commands](docs/CLI.md#run-a-paper-simulation), [reference CSVs](fixtures/expected/) and [verification record](MEMORY.md).

- Implement `serial` with three prior closes per symbol. After warm-up, require a breakout above all three, a close above the open and volume of at least 500. Record the reason for every decision. Test that changing future bars cannot alter an earlier decision.
- Use checked 64-bit integer paise. Start with ₹1,00,000, cap entries at ₹20,000 and request ten shares. Reserve funds, recheck the next opening price, fill in full or reject, and release each reservation once.
- Hold for one complete bar and sell at the following open. Process exits first and allow entries only when two future opens remain. Save ordered decisions and ledger events.
- Connect BUY, HOLD and scheduled SELL signals to trade history. Record entry and exit prices, order rejections and reasons, realized and unrealized P&L, and portfolio value at each close.

**Pass when** the 09:18 bars produce ALPHA BUY and BETA HOLD at the 09:19 close boundary. BETA's volume is 499. The ALPHA purchase at ₹102.25 and sale at ₹101.50 produce a ₹7.50 loss. Final cash must be ₹99,992.50 with no positions, reservations or pending orders.

## Phase 3 · Deliver the parallel MVP

**Completed.** The [Phase 3 report](docs/PHASE3.md) records the equality checks and benchmark results. The [run guide](docs/CLI.md#compare-parallel-runs-with-serial) covers all three modes and the comparison command.

- Add `pool` with a bounded shared queue and `partition` with stable symbol assignments. Workers read frozen inputs and publish separate results. Only the coordinator updates history and commits trades in symbol order.
- Compare every decision and ledger field against serial, excluding timing and worker IDs. Save the first differing event, field and both values. Mark cancelled or failed runs incomplete and exclude mismatches from speedup rankings.
- Test a single worker and queue slot, saturation, exceptions, cancellation and duplicate-fill prevention. Measure serial and parallel elapsed time, p50/p95/p99 latency, throughput, CPU and memory utilization for 1, 50 and 500 symbols. Compute speedup and parallel efficiency only for matched, correct runs. Record thread activity and queue waits in trace mode. Run race checks separately.

**Pass when** all three modes match. For the contention test, set BETA's volume to 500 and cash to ₹1,600. Delay each worker in turn. ALPHA must win both times, BETA must be rejected and cash must finish at ₹1,592.50. Failure tests must terminate cleanly.

## Phase 4 · Schedule dependent tasks and export traces

**Completed.** The [Phase 4 report](docs/PHASE4.md) includes a verified five-task decision, correctness results, performance measurements and three dashboard examples.

- Add `dag`. Declare the inputs and outputs of each task. Reject cycles and missing producers before replay. Allow the price and volume branches to run independently, then combine their results.
- Verify each node runs once after its prerequisites. Keep queues bounded and ensure a worker can finish ready work when the queue is full.
- Save a versioned run folder with configuration, completion status, ordered records, comparison results and optional traces. Connect tasks to decisions by run, group and symbol. Include task IDs, dependencies, worker IDs, enqueue/start/finish times, queue depth and per-worker CPU time. Validate files before marking the run complete.

**Pass when** a trace for one bar proves the dependency order and final join, invalid graphs fail early, and the fourth mode matches serial with different worker counts and small queues. Save examples of valid, mismatched and incomplete runs for Phase 5.

## Phase 5 · Add adaptive scheduling and start the UI

**Completed.** See the [Phase 5 report](docs/PHASE5.md) and [offline dashboard](viewer/index.html).

- **Weeks 9–10.** Add `adaptive`. Measure dispatch overhead, estimate task costs, batch cheap work and split expensive branches. Add bounded worker queues and work stealing. Record scheduling choices and reasons, queue depth, steal attempts and individual successful transfers between workers. Compare stealing on and off using identical workloads.
- **Weeks 11–12.** Begin UI design and implementation in `viewer/` using React and TypeScript. Import local run files after the engine exits. Show validity before performance. Build the Trading Results and Performance views with run comparison and a decision inspector linking the prior closes, thresholds, reason, reservation, fill and balance.
- Exercise both local execution and redistribution with controlled workloads. Use separate recorded seeds for tuning and evaluation.

**Pass when** all five modes match the serial reference, a saved trace explains an adaptive scheduling choice, and the viewer can explain ALPHA's trade, BETA's HOLD and a failed comparison. Invalid or incomplete runs must never appear as speedup winners.

## Phase 6 · Finish the UI and reproduce the experiment

**Completed.** The [connected dashboard and evaluation](docs/PHASE6.md) include direct uploads and verified C++ runs.

- Complete portfolio history and extend the Task Execution view with an interactive timeline. Link worker timelines, task dependencies, queue wait and depth, CPU workload distribution, work-stealing events and scheduling reasons to the selected decision. Test keyboard navigation, missing traces and incomplete imports. Show a 500-symbol burst and the competing-cash example.
- Benchmark release builds in separate processes with identical preloaded input, strategy, costs and instrumentation. Separate normal replay, accelerated bursts and CPU stress. Keep rendering, debug traces and sanitizers outside timed runs.
- Publish sample counts, p50/p95/p99 latency, bars per second, CPU time and utilization, peak resident memory and utilization, queue peaks, parallel efficiency and adaptive counters. Calculate speedup as median serial time divided by median candidate time for correct matched runs only. Include slowdowns.
- Archive input hashes, seeds, hardware, build flags, worker counts, capacities, raw measurements and comparison reports. Update setup instructions and project memory with observed evidence.

**Pass when** another person can reproduce one comparison from a clean build, inspect the first mismatch in a deliberately invalid example and verify evidence for all ten PRD requirements. Explain where scheduling overhead outweighs the benefit.

## Source notes

The six supplied documents are preserved under [docs/source](docs/source/). The copy of `rule (1).md` is named `rule.md` so the original links work. The [PRD](docs/source/PRD.md), [architecture](docs/source/ARCHITECTURE.md), [guide](docs/source/README.md), [rules](docs/source/rule.md), [memory](docs/source/MEMORY.md) and [original milestones](docs/source/phase.md) inform this proposal.

The referenced `DESIGN.md` was absent from the uploads. The three output groups follow the supplied diagram and feature list. Layouts, measurement conventions and revised week allocations are proposals. Reconcile exact layouts, file schemas, benchmark repetitions and test definitions T01–T13 with that document if supplied. Project memory records all six phases.
