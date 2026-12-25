#include "replay/session.hpp"
#include "simulation/batch.hpp"
#include <fstream>
#include <iostream>
#include <stdexcept>

using namespace paralleltrade;
namespace {
void verify(const Result& a, const Result& b) {
    if (a.initial_cash!=b.initial_cash || a.decisions!=b.decisions ||
        a.ledger!=b.ledger || a.portfolio!=b.portfolio)
        throw std::runtime_error("serial mismatch, benchmark aborted");
}
void emit(int trial, const char* strategy, std::string_view mode, std::size_t portfolios,
          std::size_t workers, std::int64_t ns) {
    if (trial >= 0)
        std::cout << trial << ',' << strategy << ',' << mode << ',' << portfolios << ','
                  << workers << ',' << ns << ",MATCH" << std::endl;
}
// A first-use sample runs in its own process with no warm-up or prior replay.
// Validate after the clock stops so the reference cannot warm the allocator.
void first_use(const Session& s, bool parallel) {
    Execution e;
    if (parallel) {
        e.mode = Mode::precompute;
        e.workers = 2;
    }
    const auto start = Clock::now();
    const auto r = simulate(s,default_cash,e);
    const auto elapsed = ns_since(start);
    verify(simulate(s),r);
    emit(0,"breakout",mode_name(e.mode),1,e.workers,elapsed);
}
void single(const Session& s, bool robust, int repeats, bool focused = false) {
    Execution e;
    e.robust = robust;
    const auto reference = simulate(s, default_cash, e);
    const std::vector<std::pair<Mode,int>> cases = {
        {Mode::serial,1}, {Mode::precompute,1}, {Mode::precompute,2},
        {Mode::precompute,4}, {Mode::adaptive,4}, {Mode::partition,4}};
    // In the focused test, balance both position and predecessor across
    // four rounds to reduce cache and allocator effects.
    constexpr int order[] = {0, 1, 3, 2};
    const auto count = focused ? 4 : cases.size();
    for (int trial=-1; trial<repeats; ++trial) {
        for (std::size_t k=0; k<count; ++k) {
            const auto pos = focused ? order[k] : k;
            const auto [mode,workers] = cases[(pos+trial+1)%count];
            e.mode = mode;
            e.workers = workers;
            const auto start = Clock::now();
            const auto r = simulate(s,default_cash,e);
            const auto elapsed = ns_since(start);
            verify(reference,r);
            emit(trial,robust?"robust31":"breakout",mode_name(mode),1,workers,elapsed);
        }
    }
}
void batch(const Session& s, int repeats) {
    std::vector<Paise> amounts;
    for (int i=1; i<=8; ++i) amounts.push_back(i*1000000LL);
    std::vector<Result> ref;
    for (auto cash : amounts) ref.push_back(simulate(s,cash));
    for (int trial=-1; trial<repeats; ++trial) {
        for (int k=0; k<3; ++k) {
            const auto workers = 1 << ((k+trial+1)%3);
            const auto start = Clock::now();
            const auto rows = simulate_batch(s,amounts,workers);
            const auto elapsed = ns_since(start);
            if (rows.size()!=ref.size()) throw std::runtime_error("batch length");
            for (std::size_t j=0; j<rows.size(); ++j) verify(ref[j],rows[j]);
            emit(trial,"breakout","batch",rows.size(),workers,elapsed);
        }
    }
}
}
int main(int argc, char** argv) try {
    const bool focused = argc==4 && std::string_view(argv[3])=="--breakout";
    const auto mode = argc==4 ? std::string_view(argv[3]) : std::string_view{};
    const bool first = mode=="--first-serial" || mode=="--first-parallel";
    if (argc!=3 && !focused && !first)
        throw std::invalid_argument("usage: speed INPUT.csv REPEATS [--breakout|--first-serial|--first-parallel]");
    const int repeats = std::stoi(argv[2]);
    if (repeats<1 || repeats>1000) throw std::invalid_argument("use 1-1000 repeats");
    std::ifstream in(argv[1]);
    auto s = load_session(in);
    if (s.symbols.size() * s.groups.size() > 200000)
        throw std::invalid_argument("speed test supports up to 200,000 bars");
    std::cout << "trial,strategy,mode,portfolios,workers,elapsed_ns,verification\n";
    if (first) {
        if (repeats!=1) throw std::invalid_argument("first-use tests require one repeat");
        first_use(s,mode=="--first-parallel");
        return 0;
    }
    single(s,false,repeats,focused);
    if (focused) return 0;
    single(s,true,repeats);
    batch(s,repeats);
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 1;
}
