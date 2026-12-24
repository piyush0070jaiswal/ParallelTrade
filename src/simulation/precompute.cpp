#include "simulation/precompute.hpp"
#include "ledger/account.hpp"
#include "strategy/robust.hpp"

#include <future>
#include <stdexcept>

namespace paralleltrade {
namespace {
void check_stop(const Execution& e) {
    if (e.stop.stop_requested() || (e.interrupted && e.interrupted()))
        throw std::runtime_error("cancelled");
}
using Symbols = std::vector<SymbolId>;

struct Row {
    Symbols pending;
    std::size_t signals = 0;
};

// The account coordinator is the only writer of reservations, positions,
// cash, order IDs, portfolio snapshots and ledger records.
struct OrderedPass {
    Account& account;
    Symbols buys, sells;

    void commit(const Session& session, const Execution& e, Result& r, Clock::time_point origin,
                const std::vector<Row>& rows, std::size_t first, std::size_t end) {
        const auto width = session.symbols.size();
        for (std::size_t i = first; i < end; ++i) {
            check_stop(e);
            const auto& g = session.groups[i];
            // A rejected request remains a BUY decision. enter() correctly
            // skips it when no reservation exists.
            for (auto id : sells) account.exit(g.start, id, g.bars[id].open);
            for (auto id : buys) account.enter(g.start, id, g.bars[id].open);
            sells.clear();
            buys.clear();
            const auto close = g.start + std::chrono::minutes{1};
            const bool can_enter = session.groups.size() - i > 2;
            for (auto id : rows[i].pending) {
                const auto index = i*width + id;
                auto& d = r.decisions[index];
                d = account.commit(close, g.bars[id], d.checks, can_enter);
                if (d.action == "SELL") sells.push_back(id);
                if (d.action == "BUY") buys.push_back(id);
                r.metrics.latency_ns[index] = ns_since(origin);
            }
            r.portfolio.push_back(account.mark(g));
        }
    }
};
} // namespace

void precompute(const Session& session, const Execution& e, Result& r, Account& account, Clock::time_point origin) {
    const auto width = session.symbols.size();
    const auto minutes = session.groups.size();
    if (width > e.trace_budget / sizeof(Checks) / minutes)
        throw std::invalid_argument("offline replay exceeds --budget-mib");
    // Check widths before any worker can read the preceding block.
    for (std::size_t i = 0; i < minutes; ++i) {
        const auto& g = session.groups[i];
        if (g.start != session.groups[0].start + std::chrono::minutes{i} || g.bars.size() != width)
            throw std::logic_error("invalid minute or group size");
    }
    check_stop(e);
    auto& m = r.metrics;
    std::vector<Row> rows(minutes);
    m.latency_ns.resize(width*minutes);
    r.decisions.resize(minutes*width);
    auto produce = [&](std::size_t id, std::size_t first, std::size_t end) {
        std::vector<History> history(width);
        // The previous block can still be running. Treat every symbol at
        // a block boundary as potentially held instead of reading its output.
        std::vector<unsigned char> prior_hit(width, first != 0);
        for (auto i = first - std::min<std::size_t>(first, 3); i < first; ++i)
            for (SymbolId j = 0; j < width; ++j) history[j].append(session.groups[i].bars[j].close);
        for (auto i = first; i < end; ++i) {
            check_stop(e);
            const auto start = e.trace ? ns_since(origin) : 0;
            const auto cpu = e.trace ? thread_ns() : -1;
            auto& pending = rows[i].pending;
            pending.reserve(width/4);
            auto latency = m.latency_ns.data() + i*width;
            auto row = r.decisions.data() + i*width;
            for (SymbolId j = 0; j < width; ++j) {
                const auto& b = session.groups[i].bars[j];
                if (b.symbol != j) throw std::logic_error("duplicate or unordered symbol");
                if (e.hook) e.hook(i, j, false);
                if (e.stress_rounds) cpu_load(b.close, e.stress_rounds);
                auto& d = row[j];
                d.checks = evaluate(b, history[j]);
                if (e.robust) d.checks.confirmed = robust_breakout(session, i, b);
                const auto reason = d.checks.hold_reason();
                // Only a BUY at the preceding close could produce a held
                // position now. Without that or a current signal the final
                // decision is known, independent of every portfolio event.
                if (reason.empty() || prior_hit[j]) {
                    pending.push_back(j);
                    rows[i].signals += reason.empty();
                } else {
                    d.action = "HOLD";
                    d.reason = reason;
                    d.order = 0;
                    latency[j] = ns_since(origin);
                }
                prior_hit[j] = reason.empty();
                history[j].append(b.close);
                if (e.hook) e.hook(i, j, true);
            }
            if (e.trace) {
                auto& t = m.tasks[i];
                t = {i, 0, 1, id, 0, 0, start, ns_since(origin)};
                t.local = true;
                if (cpu >= 0) t.cpu_ns = thread_ns() - cpu;
            }
        }
    };
    // Start all disjoint blocks. Consume ready blocks in time order while
    // later workers are still evaluating. Futures join before captures die.
    const auto workers = m.workers;
    std::vector<std::future<void>> jobs;
    for (std::size_t id = 1; id < workers; ++id)
        jobs.push_back(std::async(std::launch::async, produce, id,
                                  minutes*id/workers, minutes*(id+1)/workers));
    produce(0, 0, minutes/workers);
    std::size_t signals = 0;
    for (std::size_t i = 0; i < minutes/workers; ++i) signals += rows[i].signals;
    // Estimate ledger capacity from the first block only. This is a hint:
    // the account grows the vector normally if the remaining blocks differ.
    r.ledger.reserve(std::min(signals * workers * 5, width * minutes));
    OrderedPass pass{account, {}, {}};
    for (std::size_t id = 0; id < workers; ++id) {
        if (id) jobs[id-1].get();
        pass.commit(session, e, r, origin, rows, minutes*id/workers, minutes*(id+1)/workers);
    }
}
} // namespace paralleltrade
