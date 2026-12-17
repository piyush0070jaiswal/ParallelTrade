# ParallelTrade · System architecture

**v1.0 · Proposed design · 16 December 2026**  
[Start here](README.md) · [Detailed design](DESIGN.md) · [Requirements](PRD.md)

## 1. System boundary

A single C++20 process replays one session per run. All execution modes use the same data, strategy, time model, risk rules and paper ledger. The scheduler is the experimental variable. A local viewer reads completed run files. The engine works offline without a database, broker, cloud account or running web server.

```mermaid
flowchart TD
    A["CSV and run settings"] --> B["Validate and group data"]
    B --> C["Replay coordinator"]
    C --> D["Apply open events"]
    D --> E["Freeze close inputs"]
    E --> F["Selected scheduler"]
    F --> G["Worker pool or local execution"]
    G --> H["Ordered result slots"]
    H --> I["Commit close decisions"]
    I --> J["Advance symbol histories"]
    J -->|Next minute| C
    D --> K["Paper ledger"]
    I --> K
    K --> L["Decision and ledger records"]
    G --> M["Worker metrics"]
    M --> N["Run folder"]
    L --> N
    N --> O["Comparison and dashboard"]
```

The coordinator calls the ledger synchronously at both boundaries. Only immutable copies of completed inputs reach workers. Timing and tracing can observe the system without sending trading commands back into it.

## 2. Component contracts

| Component | Receives | Produces | Owns |
|---|---|---|---|
| Loader | File, session calendar, symbols | Validated ordered time groups | Parsed data and diagnostics |
| Replay coordinator | Groups and run configuration | Open events, frozen inputs and commit calls | Logical clock and per-symbol histories |
| Graph compiler | Declared input and output names | Validated task graph, prerequisite counts, stable node IDs | Immutable graph template |
| Scheduler | Ready work, estimated costs, capacity | Local calls or worker jobs | Queues, dependency counters and policy state |
| Workers | Immutable snapshots and ready jobs | Features or candidates in assigned slots | Temporary scratch space and private metrics |
| Strategy | Prior closes and current completed bar | BUY or HOLD plus reasons | No persistent mutable state |
| Paper ledger | Sorted candidates and new open prices | Reservations, rejections, fills and balances | Cash, open positions, pending orders and duplicate keys |
| Run writer | Ordered business records and measurements | Files, status and integrity checks | Output directory for one run |
| Comparator | Serial and candidate records | Pass or first mismatch | Comparison report |
| Local viewer | Completed run files | Charts, filters and drill-down | Display state only |

## 3. Lifecycle of a minute

A time group contains exactly one bar for each configured symbol. The engine validates the session before processing begins. A fixture can specify a short session. The strategy never receives future prices or directly reads the entire input array.

1. **Open.** For this group, settle due exits in symbol order. Then process reserved entries in symbol order using only their open prices. A due exit may free cash.
2. **Close.** Advance simulated time to the end of the minute. Copy the completed bar and three previous closes into an immutable snapshot for each symbol. Record group admission on a monotonic clock immediately before building these snapshots.
3. **Compute.** Select an execution mode. Workers read snapshots, evaluate features and write to unique result slots. No portfolio writes happen here.
4. **Join.** Once every required slot is ready, the coordinator reads candidates in ascending symbol order. A failed task aborts the group and invalidates the run.
5. **Commit.** Apply the same order and portfolio rules in every mode. For a held position, schedule its due exit. For eligible new buys, reserve cash. Save the reason and decision time per symbol.
6. **Advance.** Append current closes to each history, discard the oldest excess value and release the group after all workers have finished. The next open can now be processed.

At 09:19:00, the close for the 09:18 group precedes the open for the 09:19 group. A barrier between groups deliberately prevents later inputs overtaking unfinished work. This design makes a slow worker visible in tail latency. A future version could overlap groups using stricter per-symbol ordering.

## 4. What can execute in parallel?

```mermaid
flowchart TD
    A["One completed bar and prior history"] --> B["Maximum of three prior closes"]
    A --> C["Close above open"]
    A --> D["Volume at least 500"]
    B --> E["Close above prior maximum"]
    E --> F["Combine checks"]
    C --> F
    D --> F
    F --> G["Publish symbol candidate"]
    G --> H["Wait for group completion"]
    H --> I["Ordered portfolio checks"]
```

Build the template once from declared inputs and outputs. Reuse it across symbols. Each group supplies new counters and result slots. Independent branches can run together. During warm-up, produce an explicit HOLD without reading absent history. The same graph can also run locally in topological order.

| Mode identifier | What the scheduler does | Question it answers |
|---|---|---|
| `serial` | Evaluates each whole symbol in order on the coordinator | What result and time should we compare against? |
| `pool` | Sends whole-symbol jobs to a shared FIFO queue and a fixed number of workers | Does a shared work queue help? |
| `partition` | Assigns sorted symbol index modulo worker count to a fixed worker for the run | Does stable ownership reduce dispatch overhead? |
| `dag` | Schedules ready graph nodes individually on a shared pool | What does fine-grained dependency scheduling cost? |
| `adaptive` | Groups cheap work, splits costly branches and allows idle workers to steal ready jobs | When does changing task size help? |

Only one mode runs per process invocation. Use independent processes for peak memory measurements. Compare the same strategy kernels across all modes.

## 5. Thread ownership and pressure control

- The coordinator is the sole writer of history and portfolio state. One worker owns each output slot until it publishes completion.
- Use a mutex and condition variable for the initial queues. The last prerequisite completion makes a dependent node ready exactly once. Release the queue lock before calling a kernel.
- The coordinator can pause admission when a queue is full. Workers never wait for space while producing child jobs. They execute newly ready work locally through a bounded, iterative list or return it to the coordinator. Enforce the graph size bound before running.
- Count unfinished group work separately from queued work. An empty queue can coexist with active workers. Finish the group only after every output is ready or a failure has been joined.
- Use a fixed number of long-lived workers and bounded queues. The memory budget and cleanup order are documented in [MEMORY.md](MEMORY.md).

## 6. Failure paths

| Failure | Required behaviour | Evidence |
|---|---|---|
| Duplicate or malformed input | Stop before opening the paper ledger | Line, symbol, time and field |
| Missing dependency or graph cycle | Reject the graph before creating workers | Unresolved node names |
| Full queue | Pause the producer or run eligible children locally | Wait time, occupancy and high-water mark |
| Worker exception or cancellation | Stop admission, wake waiters, request stop and join workers. Discard the uncommitted results. | Incomplete status and failing task key |
| Ledger invariant violation | Halt immediately and retain diagnostics | Last successful event, cash, reserves and failing request |
| Disk full or interrupted export | Leave an incomplete run. Never mark it valid. | Temporary folder or error report |
| Business output mismatch | Preserve both records and block performance ranking | First ordinal, expected value and actual value |

A run starts in a fresh temporary directory. Close and validate all outputs before renaming the directory to its final name on the same filesystem. If a run fails, restart from the original data in a new directory. Version one does not resume midway through ledger operations.

## 7. Suggested repository layout

| Path | Responsibility |
|---|---|
| `CMakeLists.txt`, `src/main.cpp` | Build targets and command line |
| `src/replay/`, `src/domain/` | Input, logical clock, checked money types and event definitions |
| `src/strategy/`, `src/ledger/` | Pure calculations and single-owner paper accounting |
| `src/scheduler/` | Serial, pool, partition, graph and adaptive policies |
| `src/metrics/`, `tools/` | Timers, output writer, comparison and benchmark scripts |
| `tests/`, `fixtures/` | Unit, integration, concurrency and replay cases |
| `viewer/` | Local React and TypeScript dashboard |
| `runs/` | Generated data, normally ignored by Git |

Use Python for offline result analysis if helpful. Keep the replay path in C++20 so each scheduler executes the same kernels. Introduce persistent services only when a specific measured bottleneck or new requirement justifies them.
