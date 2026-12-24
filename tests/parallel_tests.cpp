#include "replay/session.hpp"
#include "scheduler/graph.hpp"
#include "simulation/serial.hpp"

#include <fstream>
#include <future>
#include <iostream>
#include <thread>

namespace {
using namespace paralleltrade;
using namespace std::chrono_literals;

void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

void equal_records(const Result& serial, const Result& other) {
    check(serial.decisions == other.decisions, "ordered decisions differ");
    check(serial.ledger == other.ledger, "ordered ledger differs");
    check(serial.portfolio == other.portfolio, "portfolio differs");
}

Session scaled(const Session& source, std::size_t count) {
    Session s;
    for (std::size_t i = 0; i < count; ++i) s.symbols.push_back("S" + std::to_string(1000+i));
    for (const auto& group : source.groups) {
        Group copy{group.start, {}};
        for (std::size_t i = 0; i < count; ++i) {
            auto bar = group.bars[i % 2];
            bar.symbol = i;
            copy.bars.push_back(bar);
        }
        s.groups.push_back(std::move(copy));
    }
    return s;
}

void test(Session s, Mode mode, std::string_view test_case) {
    Execution options;
    options.mode = mode;
    options.workers = 2;
    options.capacity = 1;
    options.trace = true;
    if (mode == Mode::adaptive) {
        options.dispatch_ns = 1000;
        options.estimate_ns = test_case == "contention" ? 3000 : 10000;
    }
    if (test_case == "scale") {
        for (auto n : {1, 50, 500}) {
            const auto input = scaled(s, n);
            const auto baseline = simulate(input);
            for (auto workers : {1, 2, 4}) {
                options.workers = workers;
                const auto r = simulate(input, default_cash, options);
                equal_records(baseline, r);
                const auto& m = r.metrics;
                check(m.peak_queue == 1, "single slot bound");
                if (n > 1 && (workers > 1 || mode == Mode::pool))
                    check(m.waits > 0 && m.producer_wait_ns > 0, "missing backpressure");
                check(m.latency_ns.size() == r.decisions.size(), "latency samples");
                const auto nodes = mode == Mode::dag ? breakout_graph().nodes.size() : 1;
                std::vector<int> visits(r.decisions.size()*nodes);
                for (const auto& job : m.tasks) {
                    check(job.enqueue_ns <= job.start_ns && job.start_ns <= job.end_ns,
                          "invalid trace chronology");
                    check(job.worker < options.workers, "invalid worker id");
                    const auto end = job.span ? job.first + job.span : input.symbols.size();
                    for (std::size_t i = job.first; i < end; i += job.stride) {
                        if (mode == Mode::partition)
                            check(i >= n * job.worker / std::min(n, workers) &&
                                  i < n * (job.worker+1) / std::min(n, workers), "unstable partition");
                        ++visits.at((job.group * n + i)*nodes + job.node);
                    }
                }
                check(std::ranges::all_of(visits, [](int v){return v == 1;}), "lost or repeated job");
            }
        }
    } else if (test_case == "contention") {
        s.groups[3].bars[1].volume = 500;
        const auto baseline = simulate(s, 160000);
        for (SymbolId slow : {0, 1}) {
            // Wait for the fast worker to actually publish before releasing the other.
            std::promise<void> published;
            auto ready = published.get_future();
            options.hook = [&](std::size_t group, SymbolId id, bool done) {
                if (group != 3) return;
                if (id != slow && done) published.set_value();
                if (id == slow && !done) {
                    check(ready.wait_for(3s) == std::future_status::ready, "second worker blocked");
                    std::this_thread::sleep_for(2ms);
                }
            };
            const auto r = simulate(s, 160000, options);
            equal_records(baseline, r);
            const auto nodes = mode == Mode::dag ? breakout_graph().nodes.size() : 1;
            check(r.metrics.tasks[(7+slow)*nodes-1].end_ns > r.metrics.tasks[(8-slow)*nodes-1].end_ns,
                  "order not reversed");
            check(r.portfolio.back().cash == 159250, "wrong account outcome");
        }
    } else if (test_case == "cancel" || test_case == "failure") {
        std::stop_source source;
        options.stop = source.get_token();
        options.workers = mode == Mode::adaptive ? 3 : 1;
        options.hook = [&](std::size_t g, SymbolId id, bool done) {
            if (g != 4 || id != 0 || done) return;
            std::this_thread::sleep_for(5ms);
            if (test_case == "failure") throw std::runtime_error("injected failure");
            source.request_stop();
        };
        const auto input = scaled(s, 50);
        bool caught = false;
        try { simulate(input, default_cash, options); }
        catch (const std::runtime_error& e) {
            const std::string msg(e.what());
            caught = test_case == "failure"
                ? msg.find("injected failure") != msg.npos && msg.find("group 4") != msg.npos
                : msg.find("cancelled") != msg.npos;
        }
        check(caught, "missing failure or cancellation diagnostic");
        options.hook = {};
        options.stop = {};
        equal_records(simulate(input), simulate(input, default_cash, options));
    } else if (test_case == "repeat") {
        const auto input = scaled(s, 50);
        const auto serial = simulate(input);
        options.trace = false;
        options.capacity = 3;
        options.workers = 4;
        for (int i = 0; i < 25; ++i)
            equal_records(serial, simulate(input, default_cash, options));
    } else {
        throw std::runtime_error("unknown case");
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        check(argc == 4, "expected fixture, mode and test name");
        std::ifstream input(argv[1]);
        test(paralleltrade::load_session(input),
             std::string_view(argv[2]) == "adaptive" ? Mode::adaptive :
             std::string_view(argv[2]) == "pool" ? Mode::pool :
             std::string_view(argv[2]) == "dag" ? Mode::dag : Mode::partition, argv[3]);
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
