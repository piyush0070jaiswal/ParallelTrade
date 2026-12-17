#include "simulation/serial.hpp"
#include "replay/session.hpp"
#include <algorithm>
#include <chrono>
#include <fstream>
#include <iostream>
#include <thread>

using namespace paralleltrade;
void check(bool ok, const char* why) {
    if (!ok) throw std::runtime_error(why);
}

int main(int argc, char** argv) {
    try {
        check(argc == 3, "need fixture and case");
        std::ifstream stream(argv[1]);
        auto input = load_session(stream);
        const std::string name = argv[2];
        const bool split = name == "split";
        for (std::size_t i=2; i<64; ++i) {
            input.symbols.push_back("S"+std::to_string(100+i));
            for (auto& g : input.groups) {
                auto b = g.bars[i%2];
                b.symbol = i;
                g.bars.push_back(b);
            }
        }
        const auto baseline = simulate(input, 160000);
        Execution e;
        e.mode = Mode::adaptive;
        e.workers = 3;
        e.trace = true;
        e.dispatch_ns = 1000;
        e.estimate_ns = split ? 10000 : name == "local" ? 1 : 250;
        e.capacity = split ? 1 : 32;
        e.stealing = name != "disabled";
        if (name == "auto") e.estimate_ns = e.dispatch_ns = 0;
        if (name == "transition") {
            // Make only the first local sample expensive enough to trigger splitting.
            e.estimate_ns = 0;
            e.dispatch_ns = 10000;
            e.capacity = 1;
            e.hook = [](std::size_t g, SymbolId id, bool done) {
                if (g == 0 && id == 0 && !done)
                    std::this_thread::sleep_for(std::chrono::milliseconds(10));
            };
        }
        if (name == "steal" || name == "disabled") {
            e.hook = [](std::size_t, SymbolId id, bool done) {
                if (id == 0 && !done) std::this_thread::sleep_for(std::chrono::milliseconds(4));
            };
        }
        auto r = simulate(input, 160000, e);
        check(r.decisions==baseline.decisions && r.ledger==baseline.ledger &&
              r.portfolio==baseline.portfolio, "adaptive changed output");
        const auto& m = r.metrics;
        check(m.policy.size()==input.groups.size() && m.dispatch_ns>0, "missing calibration");
        std::size_t transfers = 0;
        for (const auto& p : m.policy) {
            if (name!="auto" && name!="transition") {
                const auto expected = split ? "split" : name=="local" ? "local" : "batch";
                check(p.choice==expected, "wrong policy");
            }
            check(p.observed_ns>0 && p.peak<=e.capacity, "invalid cost or queue depth");
            transfers += p.stolen;
        }
        if (name=="steal") check(transfers>0, "no work redistributed");
        if (!e.stealing) check(transfers==0, "stole when disabled");
        check(std::size_t(std::ranges::count_if(m.tasks, [](auto& t){return t.stolen;}))==transfers,
              "lost steal event");
        if (name=="transition") {
            check(m.policy[0].choice=="local" && m.policy[1].choice=="split", "did not adapt");
            std::size_t offset = 0;
            for (std::size_t i=0; i<m.policy.size(); ++i) {
                const auto& p = m.policy[i];
                check(p.offset == offset, "incorrect trace offset");
                for (std::size_t j=0; j<p.jobs; ++j)
                    check(m.tasks.at(offset+j).group == i, "trace group misaligned");
                offset += p.jobs;
            }
            check(offset==m.tasks.size(), "trace has extra tasks");
        }
        if (name=="auto") check(m.policy[1].estimate_ns>0, "no learned cost");
        if (split) check(m.tasks.size()==r.decisions.size()*5, "missing graph nodes");
        if (name=="batch") check(m.tasks.size()<r.decisions.size(), "no grouping");
        if (name=="local") check(!m.peak_queue, "local work queued");
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
