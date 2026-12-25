#include "simulation/batch.hpp"
#include "strategy/robust.hpp"
#include <iostream>
#include <stdexcept>

using namespace paralleltrade;
namespace {
void check(bool ok, const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}
template<class F>
void rejects(F call) {
    try { call(); }
    catch (const std::exception&) { return; }
    throw std::runtime_error("expected error");
}
void equal_records(const Result& a, const Result& b) {
    check(a.initial_cash == b.initial_cash && a.decisions == b.decisions &&
          a.ledger == b.ledger && a.portfolio == b.portfolio, "different results");
}
Session fixture() {
    Session s{{"A","B","C","D","E"},{}};
    for (int t = 0; t < 67; ++t) {
        Group g{Minute{std::chrono::minutes{t}},{}};
        for (std::size_t id = 0; id < s.symbols.size(); ++id) {
            Paise price = 10000 + 10*Paise(id) + t%7 + (t%9==0 ? 140 : 0);
            g.bars.push_back({id,price-10,price,price-10,price,600});
        }
        s.groups.push_back(g);
    }
    return s;
}
}
int main(int argc, char** argv) try {
    check(argc == 2, "missing case");
    const std::string what = argv[1];
    auto s = fixture();
    Execution e;
    e.mode = Mode::precompute;
    e.workers = 4;
    if (what == "equivalence") {
        for (bool robust : {false,true}) {
            Execution ref;
            ref.robust = robust;
            auto a = simulate(s,160000,ref);
            check(!a.ledger.empty(), "expected activity");
            for (auto mode : {Mode::precompute,Mode::pool,Mode::partition,Mode::dag,Mode::adaptive}) {
                e.mode = mode;
                e.trace = true;
                e.robust = robust;
                e.capacity = 1;
                for (int w : {1,3,7}) {
                    e.workers = w;
                    const auto b = simulate(s,160000,e);
                    equal_records(a,b);
                    if (mode == Mode::precompute) {
                        check(b.metrics.tasks.size() == s.groups.size(), "trace length");
                        for (auto& task : b.metrics.tasks)
                            check(task.local && task.first == 0 && task.stride == 1 &&
                                  task.worker < e.workers && task.end_ns >= task.start_ns, "trace");
                    }
                }
            }
        }
    } else if (what == "reuse") {
        // Cross two mask word boundaries. Exercise both fills and low volume.
        for (SymbolId id = s.symbols.size(); id < 129; ++id) {
            s.symbols.push_back("T" + std::to_string(id));
            for (std::size_t i=0; i<s.groups.size(); ++i) {
                auto& bars = s.groups[i].bars;
                auto b = bars[id%5];
                b.symbol = id;
                if ((id+i)%7==0) b.volume = 0;
                bars.push_back(b);
            }
        }
        const auto ref = simulate(s, 50000000);
        for (int n=0; n<5; ++n) {
            for (auto lanes : {2,4,1,3,2}) {
                e.workers = lanes;
                e.trace = n%2;
                equal_records(ref,simulate(s,50000000,e));
            }
            e.hook = [](auto i,auto j,auto){ if (i==31 && j==65) throw std::runtime_error("failure"); };
            rejects([&]{ simulate(s,50000000,e); });
            e.hook = {};
            equal_records(ref,simulate(s,50000000,e));
        }
    } else if (what == "sparse") {
        // Dense rising signals force consecutive candidates. Large gaps can
        // reject reservations. Low-volume rows force HOLD or a scheduled exit.
        for (int t=0; t<67; ++t) {
            for (auto& bar : s.groups[t].bars) {
                bar.close = 10000 + 10*t;
                bar.open = t%8==0 ? 300000 : bar.close-5;
                bar.low = std::min(bar.close,bar.open);
                bar.high = std::max(bar.close,bar.open);
                bar.volume = t%7==0 || t%7==1 ? 0 : 600;
            }
        }
        for (auto cash : {0,105000,250000,10000000}) {
            const auto serial = simulate(s, cash);
            for (auto w : {1,2,4,11,68}) {
                e.workers = w;
                e.trace = w%2 == 0;
                const auto test = simulate(s,cash,e);
                equal_records(serial,test);
                check(test.metrics.latency_ns.size()==test.decisions.size(), "missing samples");
                for (const auto ns : test.metrics.latency_ns)
                    check(ns>0 && ns<=test.metrics.elapsed_ns, "invalid completion time");
            }
        }
        s.groups[30].bars[0].symbol = 99;
        rejects([&]{simulate(s,default_cash,e);});
    } else if (what == "causality") {
        e.robust = true;
        const auto r = simulate(s,default_cash,e);
        for (std::size_t i=40; i<s.groups.size(); ++i)
            for (auto& bar : s.groups[i].bars) bar.close = bar.high = 99000;
        const auto changed = simulate(s,default_cash,e);
        check(std::equal(r.decisions.begin(),r.decisions.begin()+200,changed.decisions.begin()),"lookahead");
        check(std::equal(r.portfolio.begin(),r.portfolio.begin()+40,changed.portfolio.begin()),"future cash");
        for (int i=0; i<31; ++i) s.groups[i].bars[0].close = 100+i;
        auto b = s.groups[31].bars[0];
        check(!robust_breakout(s,30,b),"warmup");
        b.close = 131; // median 115, MAD 8
        check(!robust_breakout(s,31,b), "strict threshold");
        b.close++;
        check(robust_breakout(s,31,b), "above threshold");
    } else if (what == "batch") {
        std::vector<Paise> amounts{0,160000,500000,160000,1000000};
        for (auto w : {1,2,8}) {
            for (bool robust : {false,true}) {
                Execution opts;
                opts.robust = robust;
                const auto r = simulate_batch(s,amounts,w,opts);
                check(r.size()==amounts.size(),"batch length");
                for (std::size_t i=0; i<r.size(); ++i)
                    equal_records(r[i],simulate(s,amounts[i],opts));
            }
        }
        rejects([&]{simulate_batch(s,amounts,0);});
        rejects([&]{simulate_batch(s,amounts,2,e);});
        rejects([&]{simulate_batch(s,{42,-1},2);});
        check(simulate_batch(s,{},2).empty(),"empty batch");
    } else if (what == "errors") {
        e.pace_us = 1;
        rejects([&]{simulate(s,default_cash,e);});
        e.pace_us = 0;
        e.trace_budget = 1;
        rejects([&]{simulate(s,default_cash,e);});
        e.trace_budget = 1000000;
        std::stop_source stop;
        e.stop = stop.get_token();
        stop.request_stop();
        rejects([&]{simulate(s,default_cash,e);});
        e.stop = {};
        e.hook = [](auto group,auto,auto){ if (group==55) throw std::runtime_error("worker failure"); };
        rejects([&]{simulate(s,default_cash,e);});
        e.hook = {};
        s.groups.back().bars.pop_back();
        rejects([&]{simulate(s,default_cash,e);});
    } else throw std::invalid_argument("unknown test");
} catch(const std::exception& ex) {
    std::cerr << ex.what() << '\n';
    return 1;
}
