#include "simulation/serial.hpp"
#include "ledger/account.hpp"
#include "simulation/precompute.hpp"
#include "strategy/robust.hpp"
#include "scheduler/workers.hpp"
#include "metrics/report.hpp"

#include <stdexcept>

namespace paralleltrade {
Result simulate(const Session& session, Paise cash, const Execution& options) {
    const auto count = session.symbols.size();
    if (!count || session.groups.empty() || cash < 0)
        throw std::invalid_argument("expected a nonempty session and nonnegative cash");
    if (!options.workers || options.workers > 256 || !options.capacity ||
        (options.mode == Mode::serial && options.workers != 1))
        throw std::invalid_argument("require 1-256 workers (serial uses 1) and positive queue capacity");
    // Compile and validate once, before creating workers or applying any open.
    const bool offline = options.mode == Mode::precompute;
    if (offline && options.pace_us) throw std::invalid_argument("precompute requires unpaced input");
    const bool adaptive = options.mode == Mode::adaptive;
    const auto nodes = (options.mode == Mode::dag || adaptive) ? breakout_graph().nodes.size() : 1;
    Result result{cash, {}, {}, {}, {}};
    result.decisions.reserve(count * session.groups.size());
    result.portfolio.reserve(session.groups.size());
    Account account(count, result);
    std::vector<History> history(count);
    std::vector<Checks> candidates(count);
    auto& m = result.metrics;
    m.pace_us = options.pace_us;
    m.stress_rounds = options.stress_rounds;
    m.robust = options.robust;
    m.mode = options.mode;
    m.workers = offline ? std::min(options.workers, session.groups.size()) : options.workers;
    m.capacity = offline || options.mode == Mode::serial ? 0 : options.capacity;
    m.latency_ns.reserve(count * session.groups.size());
    if (options.trace) {
        const auto jobs = offline ? 1 : m.mode == Mode::partition ? std::min(count, m.workers) : count;
        if (jobs > options.trace_budget / sizeof(Task) / nodes / session.groups.size())
            throw std::invalid_argument("trace exceeds buffer budget, reduce session or raise --budget-mib");
        const auto limit = jobs * nodes * session.groups.size();
        if (adaptive) m.tasks.reserve(limit);
        else m.tasks.resize(limit);
    }

    // Destruction joins the team before any referenced snapshot or slot is released.
    Workers team(session, options, history, candidates, m);
    std::stop_callback on_stop(options.stop, [&]{ team.cancel(); });
    const auto check_stop = [&] {
        if (options.stop.stop_requested() || (options.interrupted && options.interrupted()))
            throw std::runtime_error("cancelled");
    };
    if (adaptive) {
        m.policy.reserve(session.groups.size());
        m.controlled = options.estimate_ns || options.dispatch_ns;
        m.stealing = options.stealing;
        team.calibrate();
    }
    const auto cpu = process_seconds();
    const auto origin = Clock::now();
    if (offline) {
        precompute(session, options, result, account, origin);
    }
    const auto streaming_minutes = offline ? 0 : session.groups.size();
    for (std::size_t i = 0; i < streaming_minutes; ++i) {
        check_stop();
        // Absolute deadlines avoid compounding scheduler jitter. Include pacing in wall time.
        if (options.pace_us && i) {
            std::this_thread::sleep_until(origin + std::chrono::microseconds{std::int64_t(i)*options.pace_us});
            check_stop();
        }
        const auto& group = session.groups[i];
        // A contiguous minute plus one slot per symbol uniquely identifies each
        // logical order. Reject duplicate or missing keys before touching cash.
        if (group.start != session.groups.front().start + std::chrono::minutes{i}
            || group.bars.size() != count)
            throw std::logic_error("invalid minute or group size");
        for (SymbolId id = 0; id < count; ++id)
            if (group.bars[id].symbol != id)
                throw std::logic_error("duplicate or unordered symbol");

        for (const auto& bar : group.bars) account.exit(group.start, bar.symbol, bar.open);
        for (const auto& bar : group.bars) account.enter(group.start, bar.symbol, bar.open);

        // Independent calculations finish before the coordinator commits in symbol order.
        const auto admitted = Clock::now();
        if (m.mode == Mode::serial) {
            for (const auto& bar : group.bars) {
                const auto task_cpu = options.trace ? thread_ns() : -1;
                const auto start = options.trace ? ns_since(origin) : 0;
                if (options.stress_rounds) cpu_load(bar.close, options.stress_rounds);
                candidates[bar.symbol] = evaluate(bar, history[bar.symbol]);
                if (options.robust) candidates[bar.symbol].confirmed = robust_breakout(session, i, bar);
                if (options.trace) {
                    auto& t = m.tasks[i*count + bar.symbol];
                    t = {i, bar.symbol, count, 0, 0, start, start, ns_since(origin)};
                    if (task_cpu >= 0) t.cpu_ns = thread_ns() - task_cpu;
                }
            }
        } else {
            team.run(group, i, origin);
        }
        check_stop();
        const auto time = group.start + std::chrono::minutes{1};
        const bool can_enter = session.groups.size() - i > 2;
        for (const auto& bar : group.bars) {
            result.decisions.push_back(account.commit(time, bar, candidates[bar.symbol], can_enter));
            m.latency_ns.push_back(ns_since(admitted));
        }
        result.portfolio.push_back(account.mark(group));
        for (const auto& bar : group.bars) history[bar.symbol].append(bar.close);
    }
    m.elapsed_ns = ns_since(origin);
    m.cpu_seconds = process_seconds() - cpu;
    m.peak_rss_bytes = peak_rss_bytes();
    check_stop();
    const auto& last = result.portfolio.back();
    if (last.positions || last.reserved || last.pending)
        throw std::logic_error("incomplete session: outstanding positions or orders");
    return result;
}
} // namespace paralleltrade
