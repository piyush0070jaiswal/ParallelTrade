#include "simulation/serial.hpp"
#include "replay/session.hpp"

#include <algorithm>
#include <fstream>
#include <iostream>
#include <limits>

namespace {
using namespace paralleltrade;

void check(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

template<class Error, class Call>
void expect_failure(Call call) {
    try { call(); }
    catch (const Error&) { return; }
    throw std::runtime_error("expected a failure");
}

void test(Session s, std::string_view name) {
    if (name == "signals") {
        const auto result = simulate(s);
        const auto& d = result.decisions;
        check(d.size() == 12, "one decision per bar");
        for (std::size_t i = 0; i < 6; ++i)
            check(d[i].action == "HOLD" && d[i].reason == "warmup" &&
                  d[i].checks.history.count == i / 2, "warmup");
        check(d[6].checks.history.prices == std::array<Paise,3>{10000,10100,10050},
              "previous ALPHA closes");
        check(d[6].action == "BUY" && d[6].reason == "breakout", "ALPHA buy");
        check(d[7].action == "HOLD" && d[7].reason == "low_volume" &&
              d[7].checks.breakout && d[7].checks.bullish && !d[7].checks.liquid, "BETA hold");
        check(d[8].action == "SELL" && d[8].order == d[6].order, "one full holding bar");
        s.groups[3].bars[0].close = 10100;
        check(simulate(s).decisions[6].reason == "no_breakout", "strict prior maximum");
        s.groups[3].bars[0].open = s.groups[3].bars[0].close = 10200;
        check(simulate(s).decisions[6].reason == "not_bullish", "strict open");
    } else if (name == "balances") {
        const auto r = simulate(s);
        const auto& l = r.ledger;
        check(l.size() == 5, "unexpected ledger length");
        check(l[0].event == "RESERVE" && l[0].reserved == 102000 && l[0].cash == 10000000,
              "reservation");
        check(l[1].event == "RELEASE" && l[1].reserved == 0, "release once");
        check(l[2].event == "BUY_FILL" && l[2].price == 10225 && l[2].cash == 9897750,
              "actual buy cost");
        check(l[3].event == "SCHEDULE_EXIT" && l[4].event == "SELL_FILL" &&
              l[4].price == 10150 && l[4].pnl == -750, "exit");
        check(r.portfolio[3].value == 10000000 && r.portfolio[3].reserved == 102000,
              "no double counting reservations");
        check(r.portfolio[4].value == 9999350 && r.portfolio[4].unrealized == -650, "mark");
        const auto& end = r.portfolio.back();
        check(end.cash == 9999250 && end.value == end.cash && end.realized == -750 &&
              !end.positions && !end.pending && !end.reserved, "flat closing balance");
    } else if (name == "contention") {
        s.groups[3].bars[1].volume = 500;
        auto r = simulate(s, 160000);
        check(r.ledger[0].symbol == 0 && r.ledger[1].symbol == 1 &&
              r.ledger[1].event == "REJECT" && r.ledger[1].reason == "insufficient_cash" &&
              r.decisions[7].action == "BUY" && r.portfolio.back().cash == 159250,
              "inclusive threshold and sorted tie");
        // Both reserves fit exactly. The first gap must preserve BETA's reservation.
        s.groups[4].bars[1].open = 15200;
        r = simulate(s, 254000);
        check(r.ledger[3].event == "REJECT" && r.ledger[3].symbol == 0 &&
              r.ledger[5].event == "BUY_FILL" && r.ledger[5].symbol == 1, "reserve isolation");
    } else if (name == "gaps") {
        auto r = simulate(s, 102000);
        check(r.ledger.size() == 3 && r.ledger[1].event == "RELEASE" &&
              r.ledger[2].event == "REJECT" && r.portfolio.back().cash == 102000,
              "gap beyond cash");
        s.groups[4].bars[0].open = s.groups[4].bars[0].high = 200001;
        r = simulate(s);
        check(r.ledger[2].reason == "entry_cap" && !r.portfolio.back().reserved, "gap over cap");
        s.groups[3].bars[0].close = s.groups[3].bars[0].high = 200001;
        r = simulate(s);
        check(r.ledger.size() == 1 && r.ledger[0].reason == "entry_cap", "signal cap");
        s.groups[3].bars[0].close = s.groups[4].bars[0].open = 200000;
        check(simulate(s).ledger[2].event == "BUY_FILL", "inclusive entry cap");
    } else if (name == "cutoff") {
        s.groups.pop_back();
        auto r = simulate(s);
        check(r.decisions[6].action == "HOLD" && r.decisions[6].reason == "session_cutoff"
              && r.ledger.empty(), "requires two future opens");
        s.groups.resize(2);
        check(simulate(s).ledger.empty(), "short session");
    } else if (name == "future") {
        const auto before = simulate(s);
        s.groups[4].bars[0] = {0, 12000, 12500, 11900, 12400, 900};
        s.groups[5].bars[0] = {0, 13000, 13100, 12900, 13000, 100};
        const auto after = simulate(s);
        check(std::equal(before.decisions.begin(), before.decisions.begin()+8,
                         after.decisions.begin()), "future bar changed earlier decisions");
        check(before.ledger[0] == after.ledger[0] &&
              after.portfolio.back().realized == 10000, "future prices affect only later fills");
    } else if (name == "exit_first") {
        s.groups.push_back(s.groups.back());
        s.groups.back().start += std::chrono::minutes{1};
        s.groups[3].bars[0].volume = 499;
        s.groups[3].bars[1].volume = 500;
        s.groups[4].bars[0] = {0,10225,10300,10200,10300,600};
        s.groups[5].bars[0] = {0,10500,10500,10100,10120,600};
        const auto r = simulate(s, 256000);
        // BETA holds 152250 paise. ALPHA's 103000 reservation fits, its 105000
        // actual cost requires the BETA exit to settle before the ALPHA buy.
        check(r.ledger[5].event == "SELL_FILL" && r.ledger[5].symbol == 1 &&
              r.ledger[7].event == "BUY_FILL" && r.ledger[7].symbol == 0, "exits precede entries");
    } else if (name == "repeated_trades") {
        // Constant upward trend. A filled position overrides any new breakout.
        for (int i = 0; i < 10; ++i) {
            const Paise price = 10000 + i * 100;
            Group group{s.groups.front().start + std::chrono::minutes{i}, {}};
            for (SymbolId id : {0, 1})
                group.bars.push_back({id, price, price + 50, price, price + 50, 500});
            if (i < 6) s.groups[i] = group;
            else s.groups.push_back(group);
        }
        const auto r = simulate(s);
        check(r.ledger.size() == 30 && r.portfolio.back().realized == 6000,
              "three independent round trips per symbol");
        check(r.portfolio[4].positions == 2 && r.portfolio[4].unrealized == 1000 &&
              r.portfolio[4].pending == 2, "concurrent holdings");
        for (std::size_t id = 1; id <= 6; ++id) {
            const auto fills = [&](std::string_view event) {
                return std::ranges::count_if(r.ledger, [&](const auto& e) {
                    return e.order == id && e.event == event;
                });
            };
            check(fills("BUY_FILL") == 1 && fills("SELL_FILL") == 1, "duplicate fill");
        }
    } else if (name == "safety") {
        const auto max = std::numeric_limits<Paise>::max();
        s.groups.back().bars[0].open = 11000;
        expect_failure<std::overflow_error>([&]{ simulate(s, max); });
        s.groups.back().bars[0].open = max;
        expect_failure<std::overflow_error>([&]{ simulate(s); });
        s.groups[4].bars[0].open = max;
        expect_failure<std::overflow_error>([&]{ simulate(s); });
        expect_failure<std::invalid_argument>([&]{ simulate(s, -1); });
        s.groups[3].bars[1].symbol = 0;
        expect_failure<std::logic_error>([&]{ simulate(s); });
    } else {
        throw std::runtime_error("unknown case");
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        check(argc == 3, "expected input and case");
        std::ifstream input(argv[1]);
        test(paralleltrade::load_session(input), argv[2]);
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
