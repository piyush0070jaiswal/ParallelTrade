# ParallelTrade · Development phases

**Estimated duration 14 weeks · Six milestones · v1.0**  
[Start here](README.md) · [Requirements](PRD.md) · [Test definitions](DESIGN.md) · [Review rules](rule.md)

Use the weeks for planning and the exit checks to decide when to move on. All implementation items are initially open. Work on one milestone at a time and record actual results in [MEMORY.md](MEMORY.md).

| Milestone | Weeks | Outcome | Primary requirements | Evidence |
|---|---|---|---|---|
| M1 | 1 | Replay validated input | R01 | T01–T02 |
| M2 | 2–3 | Reproduce the paper trade sequentially | R02–R03 | T03–T07, T10 |
| M3 | 4–5 | Compare parallel stock processing with serial | R04–R05, R10 | T05, T09, T12 and serial comparisons |
| M4 | 6–8 | Run a graph of dependent tasks | R06 | T08–T10 and graph traces |
| M5 | 9–11 | Adapt task sizes and redistribute work | R07 | T11 and matched runs |
| M6 | 12–14 | Demonstrate and evaluate the system | R08–R09 | T01–T13 and benchmark report |

## M1 · Week 1 · Replay one session

Can the engine read the same market data in the same order every time?

- [ ] Create a C++20 CMake target, CTest suite and input directory. Extract the exact CSV from [README.md](README.md).
- [ ] Define the bar, integer price, symbol ID and group types. Write the expected six-group test first.
- [ ] Add CSV validation for malformed numbers, invalid prices, bad minutes, duplicates and missing symbols.
- [ ] Emit separate open and close events, processing the earlier bar's close before the next open at equal timestamps.
- [ ] Add the validate command and record diagnostic line numbers.

**Exit check.** Two replays produce identical ordered records. Every malformed fixture fails before simulated trading starts. Save the test output.

## M2 · Weeks 2–3 · Create a trusted serial reference

Can you explain every balance change by hand?

- [ ] Week 2. Add per-symbol history, warm-up, the three checks and stable decision reasons. Write the serial replay command.
- [ ] Week 3. Implement reservations, rechecks at the open, full fills, one-bar holding, the entry cutoff and rejection reasons.
- [ ] Export canonical decision and ledger records. Verify the example values independently before retaining the expected outputs.
- [ ] Test cash contention in sorted serial order, price gaps, cutoff behaviour and future input changes.

**Exit check.** The default example ends with ₹99,992.50, no positions and no pending orders. The limited-cash variant ends with ₹1,592.50. Save the accepted reference files and simulator configuration.

## M3 · Weeks 4–5 · Parallelize across symbols

Does distributing independent stocks improve throughput while preserving the reference results?

- [ ] Week 4. Implement a fixed pool, a bounded FIFO, group completion and clean cancellation. Add per-symbol result slots.
- [ ] Week 5. Implement stable symbol partitions. Add the comparison command, mismatch reporting and a first set of timing counters.
- [ ] Force a worker delay in each direction in the competing-cash example. Test one worker and one queue slot. Exercise worker exceptions.
- [ ] Compare serial, pool and partition on identical 1-, 50- and 500-symbol inputs. Run race checks separately from timing.

**Exit check.** Every successful comparison has identical business records. Failure tests return promptly, identify the error and release all workers. Record throughput and p99 with workload details.

**Semester fallback.** This is the earliest useful demonstration. Show the reference, two concurrent modes and the cash-contention test. Describe graph and adaptive scheduling as unfinished if you stop here.

## M4 · Weeks 6–8 · Schedule task dependencies

Which parts of one decision can safely run in parallel?

- [ ] Week 6. Define named nodes and explicit input/output declarations. Validate producer identities and reject cycles.
- [ ] Week 7. Compile a reusable graph and implement readiness counters, publication and the final join.
- [ ] Week 8. Record a trace of one symbol. Verify each node begins after every predecessor finishes and executes exactly once.
- [ ] Compare the DAG mode against serial with small queue capacities and varied worker counts. Confirm warm-up does not consume unavailable history.

**Exit check.** An invalid graph is rejected before replay. A valid trace demonstrates independent branches and a correct join. The graph run matches the serial output even if it is slower.

## M5 · Weeks 9–11 · Make parallelism adaptive

When is a job too small to send to another worker?

- [ ] Week 9. Measure submission and completion overhead. Add moving cost estimates and controllable test estimates.
- [ ] Week 10. Implement local execution, batching, splitting and per-worker queues. Reuse the same strategy functions.
- [ ] Week 11. Add work stealing, idle waiting, capacity limits and policy counters. Test a deliberately uneven workload.
- [ ] Compare stealing enabled and disabled under identical settings. Tune on one seed and evaluate on a different recorded seed.

**Exit check.** Controlled tests exercise the policy branches. Publish a trace explaining one scheduling decision. Confirm equivalent results for all five modes. Retain slow cases.

## M6 · Weeks 12–14 · Demonstrate and report

Can someone else reproduce the result and explain its limits?

- [ ] Week 12. Build the local run comparison and decision inspector. Make invalid comparisons obvious.
- [ ] Week 13. Add worker timelines and portfolio history. Test keyboard access, missing traces and incomplete results.
- [ ] Week 14. Run the benchmark protocol from [DESIGN.md](DESIGN.md). Archive manifests, raw measurements, comparison reports and at least one trace.
- [ ] Prepare a short report with hardware, build flags, workloads, p50/p95/p99, throughput, speedup, memory, errors and the weakest result.
- [ ] Reproduce one comparison from a clean build. Update the guide with verified setup commands and the project memory with evidence.

**Exit check.** Demonstrate R01–R10 and T01–T13. Publish only verified results and name the situations where scheduling overhead dominates.

## Five-minute presentation plan

| Time | Show |
|---|---|
| 0:00–1:00 | ALPHA's breakout and BETA's volume failure |
| 1:00–2:00 | One graph, its independent branches and the join |
| 2:00–3:00 | Two workers competing for cash, with reversed delays |
| 3:00–4:00 | The same burst through five scheduling policies |
| 4:00–5:00 | Measured trade-offs, a slowdown if observed and one next experiment |
