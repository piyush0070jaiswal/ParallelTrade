# ParallelTrade · Product requirements

**v1.0 · Proposed release · 16 December 2026**  
[Start here](README.md) · [Implementation plan](phase.md)

## Product decision

Build a local, offline research tool that replays intraday sessions through five execution modes. A developer can inspect a decision, compare scheduling policies under identical conditions and identify the workload at which parallel processing starts to help.

The primary user is a student building a C++ systems project. A faculty reviewer or interviewer should be able to reproduce the experiment on one machine, without a brokerage account.

## What a successful demo looks like

1. Load the two-stock fixture and step through the first signal. Explain why one stock passes while the other fails.
2. Replay a burst of 500 simultaneous stock updates. Inspect queue depth, task dependencies and which workers were busy.
3. Deliberately create two competing buy requests with insufficient cash. Show that a change in worker completion order leaves the same trade history.
4. Compare the five modes. Present latency, throughput, memory, and any slowdown along with the first differing event if a run failed.

The central question is whether adapting the number and size of tasks reduces the time to make decisions at high load. An accurately measured slowdown is a valid research result.

## Scope and priorities

**MVP at M3** includes CSV replay, a reference strategy, a simulated ledger, serial and fixed-pool execution, and automated equality checks. The **complete project at M6** adds stock partitioning, dependency scheduling, adaptive execution and a local dashboard.

| ID | User need | Required behaviour and acceptance | Due |
|---|---|---|---|
| R01 | Replay a known session | Validate the entire input before trading. The reference fixture yields 12 rows in six time groups. Duplicates, invalid bars and missing symbols fail with location and reason. | M1 |
| R02 | Explain a signal | Record three prior closes, the threshold checks and one reason per decision. The two 09:18 bars yield BUY and HOLD. No future data reaches a strategy. | M2 |
| R03 | Inspect paper trades | Show reservations, releases, rejections, fills and final balances. The fixture finishes flat with 9999250 paise. | M2 |
| R04 | Trust concurrent results | Compare ordered decision and ledger records with the serial reference. The first mismatch identifies the event, field and values. A mismatch disqualifies the run from speedup claims. | M3 onward |
| R05 | Scale across symbols | Offer both a fixed worker pool and stable stock partitions. Vary worker count independently of the dataset. One worker must complete without deadlock. | M3 |
| R06 | Understand dependencies | Show each task's inputs, prerequisites and execution order for a selected bar. Reject cycles or missing producers before replay. | M4 |
| R07 | Adapt to load | Record estimated costs, grouping choices, queue depth, and successful steals. Exercise both local and distributed execution on controlled workloads. | M5 |
| R08 | Compare performance | Export run configuration and measurements for all five modes using the same input, costs and rules. Show slower results as well as faster ones. | M6 |
| R09 | Inspect a result visually | Import saved runs locally, select a decision and show its task timeline, cash effects and reason. Surface invalid and incomplete runs. | M6 |
| R10 | Recover from pressure | Bound queues, pause replay safely on saturation, report failures and stop without a second fill. A cancelled run is explicitly incomplete. | M3 onward |

## Trading simulation contract

| Setting | Default for the reference test |
|---|---|
| Session | One synthetic day with a fixed symbol list and contiguous one-minute bars |
| Currency | INR recorded as signed 64-bit integer paise with checked arithmetic |
| Cash / maximum entry value | ₹1,00,000 / ₹20,000 |
| Eligibility | Long only, flat with no pending order, ten shares per request |
| Signal | Close greater than all three previous closes, close greater than open, volume at least 500 |
| Fill model | Next bar open, full fill or rejection, zero fees and slippage |
| Exit | After one full holding bar, sell at the following open |
| Session boundary | Allow entry signals only when the configured schedule has two more opens. End flat or flag an incomplete run. |
| Shared account | One ledger processes events in a deterministic order and checks actual fill cost again |

The simple strategy provides predictable test cases. The project does not assess its suitability for investment. Brokerage integration, real-money orders, leverage, short selling, price forecasting, options, order-book reconstruction and distributed deployment are outside this release. A later experiment could add authorized tick data, fees and delayed fills under a new version of the simulation contract.

## How to evaluate the result

| Measure | Definition | Acceptance |
|---|---|---|
| Correctness | Ordered business records against serial output, excluding performance metadata | Zero differences and zero duplicate fills |
| Decision latency | From admission of the time group to the ledger's decision for each symbol, including queue time | Report p50, p95, p99 and sample count in microseconds |
| Throughput | Completed symbol bars divided by elapsed replay seconds | Report by workload and mode |
| Speedup | Median serial elapsed time divided by median candidate elapsed time | Compare only matched, correct runs |
| Resources | Process CPU time, peak resident memory, queue high-water marks | Publish machine settings and capacity alongside the numbers |
| Adaptation | Local groups, split groups, successful steals and attempts | Demonstrate policy changes on a controlled fixture |

Use a preloaded data set and the same instrumentation setting across modes. Publish the sample size and separate correctness tests from timings. The six-minute example is too small for a meaningful latency comparison. The benchmark plan is in [DESIGN.md](DESIGN.md).

## Main risks and responses

- **Scheduling costs more than the work.** Keep a serial baseline, measure dispatch cost and group cheap operations.
- **Different completion order changes the account.** Use a single ledger and sort candidates before reserving money.
- **A chart hides errors.** Show validity before performance and expose the first mismatch.
- **A synthetic workload overstates benefits.** Separate normal bars, accelerated bursts and deliberate CPU stress in every report.
- **The semester ends early.** Deliver the M3 experiment with its tests. List unfinished modes explicitly.

## Release decision

Release the full project when R01–R10 have reproducible evidence, all five modes pass the same decision tests, and another person can repeat at least one comparison from the saved run metadata. Record deviations and limitations in [MEMORY.md](MEMORY.md).
