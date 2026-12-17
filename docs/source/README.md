# ParallelTrade · Start here

**Project guide · v1.0 · 16 December 2026**

How much faster can a multicore computer process a burst of intraday data while producing exactly the same paper trades as a single thread? Build one engine with several ways to schedule the same work. Replay an identical session through each mode and check its decisions before comparing speed.

This pack contains specifications and test data in Markdown. The engine, benchmark results and dashboard are still to be built. Unzip the project folder and open it in an editor with Markdown preview. Mermaid support is useful for the diagrams. The tables and instructions also work as plain text.

## Choose your next step

| If you want to… | Open | What to use |
|---|---|---|
| Understand the product | [PRD.md](PRD.md) | Scope, user stories and pass criteria |
| Understand the system | [ARCHITECTURE.md](ARCHITECTURE.md) | Data flow, thread ownership and failure paths |
| Write the engine or dashboard | [DESIGN.md](DESIGN.md) | Data contracts, algorithm, screen layouts and tests |
| Plan this week | [phase.md](phase.md) | Six milestones and a 14-week estimate |
| Review a change | [rule.md](rule.md) | Implementation and review checklist |
| Resume after a break | [MEMORY.md](MEMORY.md) | Decisions, current state, open questions and runtime memory |

Keep these seven documents together at the repository root. Start with the example below. Then implement the first milestone in [phase.md](phase.md). You can complete it offline with a C++20 compiler, CMake and a test runner such as CTest.

## First experiment · two stocks in six minutes

The rows below are **synthetic**. Save only the contents of the block as `fixtures/two_symbols.csv` in your future repository. Each timestamp marks the start of a one-minute bar in Indian Standard Time. Prices are integers in paise. A value of 10225 means ₹102.25.

```csv
start_ist,symbol,open_p,high_p,low_p,close_p,volume
2026-12-15T09:15:00+05:30,ALPHA,9950,10020,9930,10000,610
2026-12-15T09:15:00+05:30,BETA,14950,15020,14930,15000,610
2026-12-15T09:16:00+05:30,ALPHA,10000,10110,9990,10100,820
2026-12-15T09:16:00+05:30,BETA,15000,15110,14990,15100,820
2026-12-15T09:17:00+05:30,ALPHA,10100,10120,10030,10050,725
2026-12-15T09:17:00+05:30,BETA,15100,15120,15030,15050,725
2026-12-15T09:18:00+05:30,ALPHA,10050,10240,10020,10200,540
2026-12-15T09:18:00+05:30,BETA,15050,15240,15020,15200,499
2026-12-15T09:19:00+05:30,ALPHA,10225,10250,10130,10160,620
2026-12-15T09:19:00+05:30,BETA,15225,15250,15130,15160,620
2026-12-15T09:20:00+05:30,ALPHA,10150,10180,10100,10120,600
2026-12-15T09:20:00+05:30,BETA,15150,15180,15100,15120,600
```

### Walk through it by hand

1. Use the first three completed bars for each stock to build history. The highest previous ALPHA close is ₹101.00.
2. At 09:19, the 09:18 bar closes. ALPHA closes at ₹102.00, above the prior maximum and its opening price, with volume 540. BETA passes both price checks but its volume is one share below 500.
3. The engine combines the independent checks, requests ten ALPHA shares and reserves ₹1,020 at the signal price. The BETA decision is HOLD.
4. At the next bar's open the simulator checks the actual cost and fills at ₹102.25. Cash falls from ₹1,00,000 to ₹98,977.50. The reservation has been consumed.
5. Hold for one complete bar. At the 09:20 open, sell ten shares at ₹101.50. The simulated gross loss is ₹7.50. Zero fees and slippage are deliberate simplifications for this test.

A previous close and the next open can have the same clock time. Process the close first. The next open is a simulation convention and does not guarantee an executable market price.

| Expected check | Value |
|---|---:|
| Input rows / time groups | 12 / 6 |
| Warm-up decisions / total close decisions | 6 / 12 |
| Entry requests / buy fills / sell fills | 1 / 1 / 1 |
| Final positions / reserved paise | 0 / 0 |
| Realized result in paise | −750 |
| Final cash in paise | 9999250 |

### Make concurrency visible

Change BETA's 09:18 volume from 499 to 500 and start with ₹1,600. Each proposed trade fits separately. Both together cost more than the account holds. Delay ALPHA's worker so BETA finishes first. The ledger must still process ALPHA first by symbol, reserve its cash, reject BETA and finish with ₹1,592.50. Repeat with the delay reversed. Different winners expose a bug in the order of portfolio updates.

## First working session

- [ ] Create a repository with these documents and add the fixture above.
- [ ] Write a test expecting six time groups, each containing ALPHA then BETA.
- [ ] Build a parser which rejects a duplicate row and reports its line number.
- [ ] Print each completed group in replay order and compare two runs.
- [ ] Record the result and the next unfinished test in [MEMORY.md](MEMORY.md).

## Suggested first instruction for a coding assistant

> Read the project documents, especially phase.md and rule.md. Implement only M1 in C++20 with CMake and CTest. Extract the exact CSV from README.md. Validate it, group it by minute and replay events with the specified ordering. Include malformed-input tests. Run the tests, report the commands and update MEMORY.md with evidence. Leave trading logic, parallel execution and the UI for later milestones.
