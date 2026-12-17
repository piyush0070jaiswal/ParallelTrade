# ParallelTrade · Engine outputs and dashboard

[Six-phase roadmap](../ROADMAP.md) · [Simulation contract](source/PRD.md) · [System architecture](source/ARCHITECTURE.md)

The project compares five ways of scheduling the same simulation. The diagram below expands the adaptive path in the supplied sketch to include the four comparison modes. The coordinator owns all account changes, so worker completion order cannot decide which trade receives cash.

```mermaid
flowchart TD
    H[Historical market data] --> E[C++20 replay engine]
    E --> S[Selected scheduler]
    S --> M[Serial / Pool / Partition / DAG / Adaptive]
    M --> L[Ordered decisions and paper ledger]
    L --> T[Trading results]
    M --> P[Performance measurements]
    M --> X[Task execution traces when enabled]
    T --> F[Local run files]
    P --> F
    X --> F
    F --> D[Interactive offline dashboard]
```

## Connecting the three views

Use one local folder per run. A manifest records the run ID, input hash, strategy and session settings, mode, seed, worker count, hardware, build, instrumentation and status. Store business records separately from timings and trace events. Compare ordered business records against the serial reference and preserve the first differing event, field and values.

Within a run, select a decision by time group and symbol. An order ID links it to later fills or rejections. A task ID links it to its prerequisites and worker. For batched work, record all covered decisions. Keep simulated market timestamps separate from elapsed execution times.

A benchmark may have no trace. Offer a linked diagnostic replay with the same workload, mode and settings. Label its run ID and explain that worker timing can vary between runs. Never attribute a specific queue delay from a different run to a measured benchmark sample.

## 1. Trading results · Phase 2

| Record | What the viewer should show |
|---|---|
| Signal | BUY or HOLD with prior closes, checks and reason. SELL is the scheduled exit after one full holding bar. |
| Trade history | Order ID, symbol, side, quantity, signal time, reservation, fill time and actual entry or exit price. Keep rejected orders with the reason and any released funds. |
| Profit and loss | For each completed trade, quantity × (exit price − entry price). For open positions, quantity × (latest completed close − entry price). The reference model has zero fees and slippage. |
| Portfolio value | At each close, total cash including reserved cash once, plus the marked value of open positions. Show available cash and reserved cash separately. |

**Fixture check.** ALPHA signals at ₹102.00, enters at ₹102.25 and exits at ₹101.50. Ten shares lose ₹7.50. At the 09:19 bar's close, the position is worth ₹1,016.00 and portfolio value is ₹99,993.50. After exit the account is flat at ₹99,992.50. BETA's HOLD at volume 499 is distinct from its insufficient-cash rejection in the competing-orders test.

## 2. Performance measurements · Phases 3–6

Proposed reporting conventions for comparable runs follow the PRD. Record units, sample counts and worker counts alongside every result.

| Measure | Definition |
|---|---|
| Sequential vs parallel time | Measure replay wall time on a monotonic clock, from the first group through the last ledger commit. Preload input and exclude file export and rendering. Report the median over repeated runs per mode. |
| P50, P95, P99 latency | For every symbol, measure microseconds from group admission through its ledger decision, including queue wait. Report nearest-rank percentiles and sample count. |
| Throughput | Completed symbol bars divided by elapsed replay seconds. |
| CPU utilization | 100 × process CPU seconds during replay ÷ (elapsed seconds × available CPU capacity in cores). Record the capacity and raw CPU time. |
| Memory utilization | Report peak resident memory in MiB for each fresh process and as a percentage of the effective process or machine memory limit. Record the denominator. |
| Speedup | Median serial elapsed time ÷ median candidate elapsed time on matched workloads. Values below 1 indicate a slowdown. |
| Parallel efficiency | 100 × speedup ÷ configured compute worker count. Show the coordinator separately and label this as worker-based efficiency. |

Exclude unverified, incomplete, mismatched, controlled and traced runs from benchmark rankings. Show missing measurements as unavailable. Keep normal replay, accelerated bursts and artificial CPU stress separate. Use the tiny fixture for verification only.

## 3. Task execution data · Phases 3–5

| Trace | Evidence to capture |
|---|---|
| Thread activity | Worker and coordinator IDs, task start and finish, busy and idle intervals. |
| Task dependencies | Node ID, predecessor IDs, input and output names, readiness and completion times. Each prerequisite must finish before the dependent task starts. |
| Queue waiting time | Task start minus enqueue time, plus queue ID and depth. Mark directly executed tasks as local with no queue wait sample. |
| Work-stealing events | Timestamp, source worker, receiving worker and task ID for each successful steal. Count attempts separately. |
| CPU workload distribution | Per-thread CPU time and share of measured thread CPU time. Separate coordinator work. Show wall-clock busy time separately when CPU counters are unavailable. |
| Scheduling decisions | Local, batch, split or dispatch choice, estimated cost, dispatch overhead, queue state and reason. Include task membership for each batch. |

**End-to-end acceptance.** Select ALPHA in a traced replay, inspect its three checks and task dependencies, then follow the reservation to entry, exit and final P&L. Compare the five modes on a matched 500-symbol workload. Verify that an incomplete run stays visible with its error, cannot win a ranking and never displays invented trace data.
