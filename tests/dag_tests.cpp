#include "replay/session.hpp"
#include "scheduler/graph.hpp"
#include "simulation/serial.hpp"

#include <atomic>
#include <fstream>
#include <iostream>
#include <latch>
#include <thread>

namespace {
using namespace paralleltrade;

void require(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

void invalid(std::vector<NodeSpec> spec, std::string_view expected) {
    try {
        compile_graph(std::move(spec));
    } catch (const std::invalid_argument& e) {
        require(std::string_view(e.what()).find(expected) != std::string_view::npos, e.what());
        return;
    }
    throw std::runtime_error("invalid graph accepted");
}

void compiler() {
    invalid({{"a", {"absent"}, "x"}}, "absent");
    invalid({{"a", {"b_out"}, "a_out"}, {"b", {"a_out"}, "b_out"}}, "cycle");
    invalid({{"a", {"x"}, "x"}}, "cycle");
    invalid({{"a", {"close"}, "x"}, {"b", {"open"}, "x"}}, "producer");
    invalid({{"a", {"close"}, "x"}, {"a", {"open"}, "y"}}, "name");
    invalid({{"a", {"volume"}, "open"}}, "producer");
    invalid({{"a", {"open", "open"}, "x"}}, "duplicate input");
    invalid({}, "size");
    invalid(std::vector<NodeSpec>(65), "size");
    const auto g = compile_graph({{"join", {"x","y"}, "z"}, {"a", {"close"}, "x"},
                                  {"b", {"open"}, "y"}});
    require(g.parents[0] == std::vector<std::size_t>{1,2}, "out-of-order declarations");
    require(g.order.back() == 0 && g.roots.size() == 2, "bad topological order");
    const auto& graph = breakout_graph();
    require(graph.nodes.size() == 5 && graph.roots.size() == 3, "strategy roots");
    require(graph.parents.back().size() == 3, "final join");
}

void trace(const Session& s) {
    Execution options;
    options.mode = Mode::dag;
    options.trace = true;
    const auto& graph = breakout_graph();
    const auto nodes = graph.nodes.size();
    for (int workers : {1,2,4}) {
        for (int capacity : {1,2,32}) {
            options.workers = workers;
            options.capacity = capacity;
            const auto r = simulate(s, default_cash, options);
            const auto& tasks = r.metrics.tasks;
            require(tasks.size() == r.decisions.size()*nodes, "task count");
            require(r.metrics.peak_queue <= options.capacity, "capacity exceeded");
            for (std::size_t i = 0; i < tasks.size(); ++i) {
                const auto& t = tasks[i];
                const auto decision = i / nodes;
                require(t.node == i % nodes && t.first == decision % s.symbols.size() &&
                        t.group == decision / s.symbols.size(), "task key");
                require(t.start_ns > 0 && t.start_ns <= t.end_ns && t.worker < options.workers,
                        "missing task or invalid worker");
                require(t.ready_ns <= t.start_ns && t.depth <= options.capacity, "invalid ready time");
                if (!t.local) require(t.ready_ns <= t.enqueue_ns && t.enqueue_ns <= t.start_ns,
                                      "invalid enqueue time");
                for (auto parent : graph.parents[t.node])
                    require(tasks[decision*nodes+parent].end_ns <= t.ready_ns, "early dispatch");
                if (t.node == 0 && t.group < 3) require(t.value == -1, "unavailable history used");
            }
            require(tasks[6*nodes].value == 10100 && tasks[6*nodes+4].value == 1,
                    "ALPHA expected max and signal");
            require(tasks[7*nodes+2].value == 0 && tasks[7*nodes+4].value == 0,
                    "BETA low volume");
        }
    }
}

void pressure(const Session& s) {
    Execution opt;
    opt.mode = Mode::dag;
    opt.workers = 1;
    opt.capacity = 1;
    opt.trace = true;
    std::vector<std::size_t> visits(s.groups.size() * s.symbols.size() * 5);
    opt.node_hook = [&](std::size_t group, SymbolId id, std::size_t node) {
        ++visits.at((group*s.symbols.size()+id)*5+node);
        if (node == 0) std::this_thread::sleep_for(std::chrono::milliseconds(2));
    };
    const auto r = simulate(s, default_cash, opt);
    require(std::ranges::all_of(visits, [](auto n){return n == 1;}), "not exactly once");
    require(std::ranges::any_of(r.metrics.tasks, [](auto t){return t.local;}), "no local fallback");
    require(r.metrics.waits > 0 && r.metrics.peak_queue == 1, "no pressure");
}

void branches(const Session& s) {
    // All three independent roots must be runnable before any one of them finishes.
    Execution opt;
    opt.mode = Mode::dag;
    opt.workers = 3;
    opt.capacity = 1;
    std::latch roots(3);
    std::atomic<int> visits{0};
    opt.node_hook = [&](std::size_t group, SymbolId id, std::size_t node) {
        if (group == 3 && id == 0 && node < 3) {
            ++visits;
            roots.arrive_and_wait();
        }
    };
    auto r = simulate(s, default_cash, opt);
    require(visits == 3 && r.decisions[6].action == "BUY", "independent roots");
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 3, "expected fixture and test name");
        std::ifstream input(argv[1]);
        const auto s = load_session(input);
        const std::string_view name(argv[2]);
        if (name == "compiler") compiler();
        else if (name == "trace") trace(s);
        else if (name == "pressure") pressure(s);
        else if (name == "branches") branches(s);
        else throw std::runtime_error("unknown test");
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
