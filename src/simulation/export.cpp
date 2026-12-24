#include "simulation/serial.hpp"
#include "replay/session.hpp"
#include "metrics/report.hpp"
#include "scheduler/graph.hpp"
#include "scheduler/ranges.hpp"

#include <fstream>
#include <stdexcept>

namespace paralleltrade {
namespace {
namespace fs = std::filesystem;

template<class Write>
void write_file(const fs::path& file, Write write) {
    std::ofstream out;
    out.exceptions(std::ios::badbit | std::ios::failbit);
    out.open(file, std::ios::binary);
    write(out);
    out.close();
}

void decisions(std::ostream& out, const Session& session, const Result& result) {
    out << "bar_start_ist,decision_ist,symbol,open_p,close_p,volume,prior_1_p,prior_2_p,"
           "prior_3_p,breakout,bullish,volume_ok,signal,reason,trade_id";
    if (result.metrics.robust) out << ",robust_ok";
    out << '\n';
    std::size_t index = 0;
    for (const auto& group : session.groups) {
        const auto start = timestamp(group.start);
        const auto close = timestamp(group.start + std::chrono::minutes{1});
        for (const auto& bar : group.bars) {
            const auto& d = result.decisions.at(index++);
            const auto& h = d.checks.history;
            out << start << ',' << close << ',' << session.symbols[bar.symbol] << ','
                << bar.open << ',' << bar.close << ',' << bar.volume;
            for (std::size_t i = 0; i < h.prices.size(); ++i) {
                out << ',';
                if (i < h.count) out << h.prices[i];
            }
            out << ',';
            if (h.count == h.prices.size()) out << d.checks.breakout;
            out << ',' << d.checks.bullish << ',' << d.checks.liquid << ','
                << d.action << ',' << d.reason << ',';
            if (d.order) out << d.order;
            if (result.metrics.robust) out << ',' << d.checks.confirmed;
            out << '\n';
        }
    }
}

void trades(std::ostream& out, const Session& session, const Result& result) {
    out << "trade_id,symbol,quantity,entry_ist,entry_p,exit_ist,exit_p,pnl_p\n";
    std::vector<const LedgerEvent*> entries(session.symbols.size());
    for (const auto& event : result.ledger) {
        auto& entry = entries.at(event.symbol);
        if (event.event == "BUY_FILL") {
            if (entry) throw std::logic_error("duplicate entry fill");
            entry = &event;
        } else if (event.event == "SELL_FILL") {
            if (!entry || entry->order != event.order) throw std::logic_error("unmatched exit");
            out << event.order << ',' << session.symbols[event.symbol] << ',' << quantity << ','
                << timestamp(entry->time) << ',' << entry->price << ',' << timestamp(event.time)
                << ',' << event.price << ',' << event.pnl << '\n';
            entry = nullptr;
        }
    }
    if (std::ranges::any_of(entries, [](auto entry){ return entry != nullptr; }))
        throw std::logic_error("unmatched entry");
}

// Reopen every closed CSV and check its shape before publishing the directory.
void validate_csv(const fs::path& file, std::size_t rows) {
    std::ifstream in(file, std::ios::binary);
    std::string line;
    if (!std::getline(in, line) || line.empty())
        throw std::runtime_error("missing CSV header: " + file.string());
    const auto commas = std::ranges::count(line, ',');
    std::size_t found = 0;
    while (std::getline(in, line)) {
        if (in.eof() || std::ranges::count(line, ',') != commas)
            throw std::runtime_error("incomplete CSV record: " + file.string());
        ++found;
    }
    if (in.bad() || found != rows)
        throw std::runtime_error("incomplete CSV file: " + file.string());
}

void export_files(const Session& session, const Result& r, const fs::path& temp) {
    // A failed export remains visibly incomplete. Only publish closed files.
    const auto decisions_count = session.symbols.size() * session.groups.size();
    const auto trade_count = std::ranges::count(r.ledger, "SELL_FILL", &LedgerEvent::event);
    auto save_decisions = [&] {
        write_file(temp / "decisions.csv", [&](auto& out){ decisions(out, session, r); });
        validate_csv(temp / "decisions.csv", decisions_count);
    };
    auto save_ledger = [&] {
        write_file(temp / "ledger.csv", [&](auto& out) {
            out << "sequence,time_ist,symbol,trade_id,event,reason,quantity,price_p,cash_p,"
                   "reserved_p,available_p,realized_change_p\n";
            std::size_t seq = 0;
            for (const auto& e : r.ledger)
                out << ++seq << ',' << timestamp(e.time) << ',' << session.symbols[e.symbol] << ','
                    << e.order << ',' << e.event << ',' << e.reason << ',' << quantity << ','
                    << e.price << ',' << e.cash << ',' << e.reserved << ',' << e.cash - e.reserved
                    << ',' << e.pnl << '\n';
        });
        validate_csv(temp / "ledger.csv", r.ledger.size());
    };
    auto save_trades = [&] {
        write_file(temp / "trades.csv", [&](auto& out){ trades(out, session, r); });
        validate_csv(temp / "trades.csv", trade_count);
    };
    // Independent writers read the same immutable records. No shared streams.
    // Each closes and validates its own CSV before the directory is published.
    const auto writers = r.metrics.mode == Mode::precompute && decisions_count >= 16384
                       ? std::min<std::size_t>(r.metrics.workers, 3) : 1;
    parallel_ranges(3, writers, [&](auto, auto first, auto end) {
        for (auto job = first; job < end; ++job) {
            if (job == 0) save_decisions();
            if (job == 1) save_ledger();
            if (job == 2) save_trades();
        }
    });
    write_file(temp / "portfolio.csv", [&](auto& out) {
        out << "close_ist,cash_p,reserved_p,available_p,positions,pending,realized_p,"
               "unrealized_p,value_p\n";
        for (const auto& p : r.portfolio)
            out << timestamp(p.time) << ',' << p.cash << ',' << p.reserved << ','
                << p.cash - p.reserved << ',' << p.positions << ',' << p.pending << ','
                << p.realized << ',' << p.unrealized << ',' << p.value << '\n';
    });
    write_file(temp / "config.csv", [&](auto& out) {
        out << "version,mode,start_ist,minutes,symbols,initial_cash_p,entry_cap_p,quantity,"
               "prior_closes,min_volume,holding_bars,fill,fees_p,slippage_p";
        const bool experiment = r.metrics.pace_us || r.metrics.stress_rounds;
        if (r.metrics.robust) out << ",strategy";
        if (experiment) out << ",pace_us,stress_rounds";
        out << '\n'
            << "1," << mode_name(r.metrics.mode) << ',' << timestamp(session.groups.front().start) << ','
            << session.groups.size() << ',' << session.symbols.size() << ',' << r.initial_cash
            << ',' << entry_cap << ',' << quantity << ",3," << min_volume
            << ",1,next_open,0,0";
        if (r.metrics.robust) out << ",robust31";
        if (experiment) out << ',' << r.metrics.pace_us << ',' << r.metrics.stress_rounds;
        out << '\n';
    });
    write_file(temp / "metrics.csv", [&](auto& out){ write_metrics(out, session, r.metrics); });
    const auto& m = r.metrics;
    const auto id = "run-" + std::to_string(std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count());
    if (m.mode == Mode::adaptive) {
        write_file(temp / "policy.csv", [&](auto& out) {
            out << "group,choice,reason,estimate_ns,dispatch_ns,observed_ns,jobs,peak_queue,steal_attempts,steals\n";
            std::size_t group = 0;
            for (const auto& p : m.policy)
                out << group++ << ',' << p.choice << ',' << p.reason << ',' << p.estimate_ns
                    << ',' << p.dispatch_ns << ',' << p.observed_ns << ',' << p.jobs << ','
                    << p.peak << ',' << p.attempts << ',' << p.stolen << '\n';
        });
        validate_csv(temp / "policy.csv", session.groups.size());
    }
    const bool split = std::ranges::any_of(m.policy, [](auto p){return p.choice == "split";});
    const auto nodes = (m.mode == Mode::dag || split) ? breakout_graph().nodes.size() : 0;
    if (nodes) {
        write_file(temp / "graph.csv", write_graph);
        validate_csv(temp / "graph.csv", nodes);
    }
    if (!m.tasks.empty()) {
        write_file(temp / "trace.csv", [&](auto& out){ write_trace(out, session, m, id); });
        write_file(temp / "workers.csv", [&](auto& out){ write_workers(out, m); });
        validate_csv(temp / "trace.csv", m.tasks.size());
        validate_csv(temp / "workers.csv", m.workers + (m.mode == Mode::adaptive));
    }
    write_file(temp / "manifest.csv", [&](auto& out) {
        out << "schema_version,run_id,mode,workers,groups,symbols,decisions,ledger_events,"
               "trades,graph_nodes,trace_rows\n"
            << "2," << id << ',' << mode_name(m.mode) << ',' << m.workers << ','
            << session.groups.size() << ',' << session.symbols.size() << ',' << decisions_count
            << ',' << r.ledger.size() << ',' << trade_count << ',' << nodes << ','
            << m.tasks.size() << '\n';
    });
    validate_csv(temp / "config.csv", 1);
    validate_csv(temp / "metrics.csv", 1);
    validate_csv(temp / "manifest.csv", 1);
    validate_csv(temp / "portfolio.csv", session.groups.size());
}
} // namespace

Result run_to_directory(const Session& session, Paise cash, const Execution& options,
                        const fs::path& output) {
    auto dest = output.lexically_normal();
    if (dest.filename().empty()) dest = dest.parent_path();
    const fs::path temp = dest.string() + ".partial";
    if (dest.empty() || dest.filename().string().ends_with(".partial") ||
        fs::exists(dest) || !fs::create_directories(temp))
        throw std::runtime_error("choose a new output folder: " + output.string());
    try {
        write_file(temp / "status.txt", [](auto& out){ out << "incomplete\n"; });
        auto r = simulate(session, cash, options);
        export_files(session, r, temp);
        if (options.stop.stop_requested() || (options.interrupted && options.interrupted()))
            throw std::runtime_error("cancelled");
        write_file(temp / "status.txt", [](auto& out){ out << "complete\n"; });
        fs::rename(temp, dest);
        return r;
    } catch (const std::exception& e) {
        std::ofstream(temp / "status.txt") << "incomplete\n" << e.what() << '\n';
        throw;
    }
}
} // namespace paralleltrade
