#include "replay/session.hpp"
#include "simulation/serial.hpp"

#include "simulation/compare.hpp"
#include "simulation/batch.hpp"

#include <atomic>
#include <charconv>
#include <csignal>
#include <fstream>
#include <iostream>
#include <set>

namespace {
using namespace paralleltrade;
std::atomic_flag interrupted = ATOMIC_FLAG_INIT;
void interrupt(int) { interrupted.test_and_set(); }

constexpr auto usage =
    "Usage: paralleltrade validate|replay|simulate --input FILE [--symbols ALPHA,BETA]\n"
    "       [--start YYYY-MM-DDTHH:MM:00+05:30 --minutes N] [--budget-mib N]\n"
    "       simulate requires --output NEW_DIR [--mode serial|pool|partition|dag|adaptive|precompute] [--cash-paise N]\n"
    "                [--workers N] [--queue-capacity N] [--trace]\n"
    "       paralleltrade batch --input FILE --balances-paise N,N,... [--workers N]\n"
    "       simulate and batch: [--strategy breakout|robust31]\n"
    "       experiments [--pace-us N | --stress-rounds N]\n"
    "       adaptive options [--stealing on|off] [--estimate-ns N] [--dispatch-ns N]\n"
    "       paralleltrade compare --reference SERIAL_DIR --candidate RUN_DIR [--output NEW_FILE]\n";

int positive_int(std::string_view option, std::string_view text) {
    int n{};
    const auto end = text.data() + text.size();
    const auto result = std::from_chars(text.data(), end, n);
    if (result.ec != std::errc{} || result.ptr != end || n <= 0)
        throw std::invalid_argument(std::string(option) + " requires a positive integer");
    return n;
}

struct Command {
    std::string_view action;
    std::string path;
    Options options;
    Paise cash = default_cash;
    std::string output, reference, candidate;
    Execution execution;
    std::vector<Paise> balances;
};

Command arguments(int argc, char** argv) {
    if (argc < 2) throw std::invalid_argument("missing command");
    Command cmd{};
    cmd.action = argv[1];
    if (cmd.action != "validate" && cmd.action != "replay" && cmd.action != "simulate" && cmd.action != "compare" && cmd.action != "batch")
        throw std::invalid_argument("unknown command");
    std::set<std::string_view> seen;
    for (int i = 2; i < argc; ++i) {
        const std::string_view flag(argv[i]);
        if (!seen.insert(flag).second)
            throw std::invalid_argument("duplicate option " + std::string(flag));
        if (cmd.action == "simulate" && flag == "--trace") {
            cmd.execution.trace = true;
            continue;
        }
        if (i + 1 == argc) throw std::invalid_argument("missing value for " + std::string(flag));
        std::string_view value(argv[++i]);
        if (cmd.action == "compare") {
            if (flag == "--reference") cmd.reference = value;
            else if (flag == "--candidate") cmd.candidate = value;
            else if (flag == "--output") cmd.output = value;
            else throw std::invalid_argument("unknown compare option " + std::string(flag));
            continue;
        }
        if ((cmd.action == "simulate" || cmd.action == "batch") && flag == "--strategy") {
            if (value != "breakout" && value != "robust31")
                throw std::invalid_argument("use breakout or robust31");
            cmd.execution.robust = value == "robust31";
        } else if (cmd.action == "batch" && flag == "--balances-paise") {
            for (;;) {
                const auto comma = value.find(',');
                const auto field = value.substr(0, comma);
                const auto end = field.data() + field.size();
                Paise cash{};
                const auto parsed = std::from_chars(field.data(), end, cash);
                if (parsed.ec != std::errc{} || parsed.ptr != end || field.starts_with('-'))
                    throw std::invalid_argument("use comma-separated nonnegative paise");
                cmd.balances.push_back(cash);
                if (comma == value.npos) break;
                value.remove_prefix(comma+1);
            }
        } else if (flag == "--input") {
            cmd.path = value;
        } else if (cmd.action == "simulate" && flag == "--output") {
            cmd.output = value;
        } else if (cmd.action == "simulate" && flag == "--mode") {
            if (value == "precompute") cmd.execution.mode = Mode::precompute;
            else if (value == "pool") cmd.execution.mode = Mode::pool;
            else if (value == "partition") cmd.execution.mode = Mode::partition;
            else if (value == "dag") cmd.execution.mode = Mode::dag;
            else if (value == "adaptive") cmd.execution.mode = Mode::adaptive;
            else if (value != "serial") throw std::invalid_argument("unknown execution mode");
        } else if (cmd.action == "simulate" && flag == "--pace-us") {
            cmd.execution.pace_us = positive_int(flag,value);
        } else if (cmd.action == "simulate" && flag == "--stress-rounds") {
            cmd.execution.stress_rounds = positive_int(flag,value);
        } else if (cmd.action == "simulate" && flag == "--stealing") {
            if (value != "on" && value != "off") throw std::invalid_argument("use --stealing on or off");
            cmd.execution.stealing = value == "on";
        } else if (cmd.action == "simulate" && flag == "--estimate-ns") {
            cmd.execution.estimate_ns = positive_int(flag, value);
        } else if (cmd.action == "simulate" && flag == "--dispatch-ns") {
            cmd.execution.dispatch_ns = positive_int(flag, value);
        } else if ((cmd.action == "simulate" || cmd.action == "batch") && flag == "--workers") {
            cmd.execution.workers = positive_int(flag, value);
        } else if (cmd.action == "simulate" && flag == "--queue-capacity") {
            cmd.execution.capacity = positive_int(flag, value);
        } else if (cmd.action == "simulate" && flag == "--cash-paise") {
            const auto end = value.data() + value.size();
            const auto parsed = std::from_chars(value.data(), end, cmd.cash);
            if (parsed.ec != std::errc{} || parsed.ptr != end || value.starts_with('-'))
                throw std::invalid_argument("--cash-paise requires a nonnegative 64-bit integer");
        } else if (flag == "--symbols") {
            while (true) {
                const auto comma = value.find(',');
                cmd.options.symbols.emplace_back(value.substr(0, comma));
                if (comma == value.npos) break;
                value.remove_prefix(comma + 1);
            }
        } else if (flag == "--start") {
            cmd.options.start = parse_minute(value);
        } else if (flag == "--minutes") {
            cmd.options.minutes = positive_int(flag, value);
        } else if (flag == "--budget-mib") {
            const auto mib = positive_int(flag, value);
            constexpr std::size_t unit = 1024 * 1024;
            if (static_cast<std::size_t>(mib) > SIZE_MAX / unit)
                throw std::invalid_argument("budget too large");
            cmd.options.buffer_budget = mib * unit;
        } else {
            throw std::invalid_argument("unknown option " + std::string(flag));
        }
    }
    if (cmd.action == "compare") {
        if (cmd.reference.empty() || cmd.candidate.empty())
            throw std::invalid_argument("compare needs --reference and --candidate");
        return cmd;
    }
    if (cmd.execution.mode != Mode::adaptive && (seen.contains("--stealing") ||
        seen.contains("--estimate-ns") || seen.contains("--dispatch-ns")))
        throw std::invalid_argument("scheduling controls require adaptive mode");
    if (cmd.execution.pace_us && cmd.execution.stress_rounds)
        throw std::invalid_argument("choose either pacing or stress");
    cmd.execution.trace_budget = cmd.options.buffer_budget;
    if (cmd.action == "batch" && cmd.balances.empty())
        throw std::invalid_argument("batch requires --balances-paise");
    if ((cmd.execution.mode != Mode::serial || cmd.action == "batch") && !seen.contains("--workers"))
        cmd.execution.workers = 2;
    if (cmd.execution.workers > 256 || (cmd.action != "batch" && cmd.execution.mode == Mode::serial &&
        (cmd.execution.workers != 1 || seen.contains("--queue-capacity"))))
        throw std::invalid_argument("use 1-256 workers for parallel modes, serial takes no queue");
    if (cmd.action == "simulate" && cmd.output.empty())
        throw std::invalid_argument("--output is required for simulate");
    if (cmd.path.empty()) throw std::invalid_argument("--input is required");
    if (cmd.options.start.has_value() != (cmd.options.minutes > 0))
        throw std::invalid_argument("--start and --minutes must be used together");
    return cmd;
}
} // namespace

int main(int argc, char** argv) {
    if (argc == 2 && std::string_view(argv[1]) == "--help") {
        std::cout << usage;
        return 0;
    }
    try {
        auto cmd = arguments(argc, argv);
        if (cmd.action == "compare") {
            const auto comparison = compare_runs(cmd.reference, cmd.candidate);
            if (!cmd.output.empty()) {
                if (std::filesystem::exists(cmd.output)) throw std::runtime_error("report already exists");
                std::ofstream out(cmd.output);
                out.exceptions(std::ios::failbit | std::ios::badbit);
                out << comparison.report << '\n';
                out.close();
            }
            std::cout << comparison.report << '\n';
            return comparison.matched ? 0 : 3;
        }
        if (cmd.action == "simulate" || cmd.action == "batch") {
            std::signal(SIGINT, interrupt);
            cmd.execution.interrupted = [] { return interrupted.test(); };
        }
        std::ifstream input(cmd.path, std::ios::binary);
        if (!input) throw InputError("cannot open " + cmd.path);
        const auto session = load_session(input, cmd.options);
        if (cmd.action == "batch") {
            const auto workers = std::min(cmd.balances.size(), cmd.execution.workers);
            cmd.execution.workers = 1;
            const auto start = Clock::now();
            const auto batch = simulate_batch(session, cmd.balances, workers, cmd.execution);
            const auto elapsed = ns_since(start);
            std::cout << "index,strategy,initial_p,final_p,pnl_p,trades,workers,batch_ns\n";
            for (std::size_t i = 0; i < batch.size(); ++i) {
                const auto& r = batch[i];
                const auto& end = r.portfolio.back();
                std::cout << i << ',' << (cmd.execution.robust ? "robust31" : "breakout")
                          << ',' << r.initial_cash << ',' << end.cash << ',' << end.realized
                          << ',' << std::ranges::count(r.ledger, "SELL_FILL", &LedgerEvent::event)
                          << ',' << workers << ',' << elapsed << '\n';
            }
        } else if (cmd.action == "validate") {
            std::cout << "Valid: " << session.groups.size() * session.symbols.size() << " rows, "
                      << session.groups.size() << " groups, " << session.symbols.size() << " symbols\n";
        } else if (cmd.action == "simulate") {
            const auto result = run_to_directory(session, cmd.cash, cmd.execution, cmd.output);
            const auto& end = result.portfolio.back();
            const auto count = [&](std::string_view event) {
                return std::ranges::count(result.ledger, event, &LedgerEvent::event);
            };
            std::cout << mode_name(cmd.execution.mode) << ": " << result.decisions.size() << " decisions, "
                      << count("BUY_FILL") << " buy fills, " << count("SELL_FILL") << " sell fills, "
                      << count("REJECT") << " rejected\n"
                      << "Final cash: " << end.cash << " paise, P&L: " << end.realized
                      << " paise, positions: " << end.positions << ", pending: " << end.pending
                      << ", reserved: " << end.reserved << " paise\nSaved: " << cmd.output << '\n';
        } else {
            write_events(session, std::cout);
        }
        if (!std::cout.flush()) throw std::runtime_error("output write failed");
    } catch (const std::invalid_argument& error) {
        std::cerr << error.what() << '\n' << usage;
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "Error: " << error.what() << '\n';
        return 1;
    }
}
