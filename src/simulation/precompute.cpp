#include "simulation/precompute.hpp"
#include "ledger/account.hpp"
#include "strategy/robust.hpp"

#include "scheduler/block_team.hpp"
#include <bit>
#include <stdexcept>

namespace paralleltrade {
namespace {
void check_stop(const Execution &e) {
    if (e.stop.stop_requested() || (e.interrupted && e.interrupted()))
        throw std::runtime_error("cancelled");
}
using Mask = std::uint64_t;

// A bit represents one symbol, in ascending cash priority. Each worker owns
// complete rows. No individual per-minute heap allocations or shared queues.
struct Pending {
    std::size_t words;
    std::vector<Mask> bits;
    explicit Pending(std::size_t width, std::size_t minutes)
        : words((width + 63) / 64), bits(words * minutes) {}
    Mask *row(std::size_t i) { return bits.data() + i * words; }
};

template <class F> void visit(const Mask *row, std::size_t words, F fn) {
    for (std::size_t k = 0; k < words; ++k)
        for (auto m = row[k]; m; m &= m - 1)
            fn(k * 64 + std::countr_zero(m));
}

struct Ordered {
    std::vector<Mask> buys, sells;
    std::size_t next = 0;
    explicit Ordered(std::size_t words) : buys(words), sells(words) {}
    void commit(const Session &session, const Execution &e, Result &r, Account &account,
                Clock::time_point origin, Pending &pending, std::size_t end) {
        const auto width = session.symbols.size();
        for (; next < end; ++next) {
            const auto i = next;
            check_stop(e);
            const auto &g = session.groups[i];
            visit(sells.data(), pending.words,
                  [&](auto j) { account.exit(g.start, j, g.bars[j].open); });
            visit(buys.data(), pending.words,
                  [&](auto j) { account.enter(g.start, j, g.bars[j].open); });
            std::fill(sells.begin(), sells.end(), 0);
            std::fill(buys.begin(), buys.end(), 0);
            const auto close = g.start + std::chrono::minutes{1};
            const bool can_enter = session.groups.size() - i > 2;
            visit(pending.row(i), pending.words, [&](auto j) {
                const auto index = i * width + j;
                auto &d = r.decisions[index];
                d = account.commit(close, g.bars[j], d.checks, can_enter);
                const Mask bit = Mask{1} << (j % 64);
                if (d.action == "SELL")
                    sells[j / 64] |= bit;
                if (d.action == "BUY")
                    buys[j / 64] |= bit;
                r.metrics.latency_ns[index] = ns_since(origin);
            });
            r.portfolio.push_back(account.mark(g));
        }
    }
};
} // namespace

void precompute(const Session &session, const Execution &e, Result &r, Account &account,
                Clock::time_point origin) {
    const auto width = session.symbols.size();
    const auto minutes = session.groups.size();
    if (width > e.trace_budget / sizeof(Checks) / minutes)
        throw std::invalid_argument("offline replay exceeds --budget-mib");
    // Check widths before any worker can read the preceding block.
    for (std::size_t i = 0; i < minutes; ++i) {
        const auto &g = session.groups[i];
        if (g.start != session.groups[0].start + std::chrono::minutes{i} || g.bars.size() != width)
            throw std::logic_error("invalid minute or group size");
    }
    check_stop(e);
    auto &m = r.metrics;
    Pending pending(width, minutes);
    const auto blocks = std::min(minutes, m.workers * 5);
    std::vector<std::atomic<bool>> ready(blocks);
    Ordered ordered(pending.words);
    std::size_t consumed = 0;
    // Only the submitting thread consumes contiguous completed blocks.
    // No spinning: if an earlier block is outstanding, compute another one.
    auto drain = [&] {
        while (consumed < blocks && ready[consumed].load(std::memory_order_acquire)) {
            ++consumed;
            ordered.commit(session, e, r, account, origin, pending, minutes * consumed / blocks);
        }
    };
    r.ledger.reserve(width * minutes / 2);
    m.latency_ns.resize(width * minutes);
    r.decisions.resize(minutes * width);
    run_blocks(m.workers, blocks, [&](std::size_t id, std::size_t block) {
        const auto first = minutes * block / blocks;
        const auto end = minutes * (block + 1) / blocks;
        const auto fast = !e.robust && !e.hook && !e.stress_rounds;
        // At most three preceding closes, always read from immutable input.
        // Reconstruct the exact partially filled history for the warm-up bars.
        auto history = [&](std::size_t i, SymbolId j) {
            History h;
            for (auto k = i - std::min<std::size_t>(i, 3); k < i; ++k)
                h.append(session.groups[k].bars[j].close);
            return h;
        };
        std::array<unsigned char, 64> previous;
        std::vector<unsigned char> more(width > 64 ? width : 0);
        auto *prior_hit = width > 64 ? more.data() : previous.data();
        // At a boundary the preceding provider may still be running.
        // Defer the entire row to the coordinator in that case.
        std::fill_n(prior_hit, width, first != 0);
        for (auto i = first; i < end; ++i) {
            check_stop(e);
            const auto start = e.trace ? ns_since(origin) : 0;
            const auto cpu = e.trace ? thread_ns() : -1;
            auto *mask = pending.row(i);
            auto latency = m.latency_ns.data() + i * width;
            auto row = r.decisions.data() + i * width;
            auto finish = [&](SymbolId j, const Checks &checks) {
                auto &d = row[j];
                d.checks = checks;
                const auto reason = checks.hold_reason();
                if (reason.empty() || prior_hit[j]) {
                    mask[j / 64] |= Mask{1} << (j % 64);
                } else {
                    d.action = "HOLD";
                    d.reason = reason;
                    d.order = 0;
                    latency[j] = ns_since(origin);
                }
                prior_hit[j] = reason.empty();
            };
            const auto &bars = session.groups[i].bars;
            if (fast && i >= 3) {
                const auto &a = session.groups[i - 3].bars;
                const auto &b = session.groups[i - 2].bars;
                const auto &c = session.groups[i - 1].bars;
                for (SymbolId j = 0; j < width; ++j) {
                    if (bars[j].symbol != j)
                        throw std::logic_error("duplicate or unordered symbol");
                    const History prior{{a[j].close, b[j].close, c[j].close}, 3};
                    finish(j, evaluate(bars[j], prior));
                }
            } else
                for (SymbolId j = 0; j < width; ++j) {
                    const auto &b = bars[j];
                    if (b.symbol != j)
                        throw std::logic_error("duplicate or unordered symbol");
                    if (e.hook)
                        e.hook(i, j, false);
                    if (e.stress_rounds)
                        cpu_load(b.close, e.stress_rounds);
                    auto checks = evaluate(b, history(i, j));
                    if (e.robust)
                        checks.confirmed = robust_breakout(session, i, b);
                    finish(j, checks);
                    if (e.hook)
                        e.hook(i, j, true);
                }
            if (e.trace) {
                auto &t = m.tasks[i];
                t = {i, 0, 1, id, 0, 0, start, ns_since(origin)};
                t.local = true;
                if (cpu >= 0)
                    t.cpu_ns = thread_ns() - cpu;
            }
        }
        ready[block].store(true, std::memory_order_release);
        if (id == 0)
            drain();
    });
    drain();
}
} // namespace paralleltrade
