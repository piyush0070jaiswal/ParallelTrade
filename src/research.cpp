// Daily research engine. Evaluate independent price histories in parallel.
// A single coordinator processes exits, then entries in symbol order at each open.
#include "scheduler/block_team.hpp"
#include "strategy/robust.hpp"
#include <bit>
#include <cmath>
#include <iostream>

using namespace paralleltrade;
using Clock = std::chrono::steady_clock;
struct Config {
    int n, days, workers, hold, fee, slip, allocation, limit, halt, trials;
    Paise capital;
    std::string rule;
};
struct Trade {
    int id, day, exit;
    Paise qty, buy, sell, costs, net;
    bool operator==(const Trade &) const = default;
};
struct Result {
    std::vector<Trade> trades;
    std::vector<Paise> curve;
    int skipped = 0, stopped = -1;
    bool operator==(const Result &) const = default;
};
using Signals = std::vector<unsigned char>;
void signals(const Session &session, const Config &cfg, Signals &out, int id) {
    History history;
    std::vector<double> prices;
    double fast = 0, slow = 0, signal = 0;
    for (int i = 0; i < cfg.days; ++i) {
        const auto &bar = session.groups[i].bars[id];
        if (!bar.close)
            continue; // leading days before the listing
        const auto p = double(bar.close);
        prices.push_back(p);
        const auto n = prices.size();
        bool enter = false;
        if (cfg.rule == "Breakout" || cfg.rule == "Robust") {
            enter = evaluate(bar, history).hold_reason().empty();
            if (enter && cfg.rule == "Robust")
                enter = n > 31 && robust_breakout(session, i, bar);
            history.append(bar.close);
        } else if (cfg.rule == "MACD") {
            if (n == 1)
                fast = slow = p;
            const double prev = fast - slow - signal;
            fast += (p - fast) * 2 / 13;
            slow += (p - slow) * 2 / 27;
            signal += (fast - slow - signal) * 0.2;
            enter = n >= 35 && prev <= 0 && fast - slow > signal;
        } else if (cfg.rule == "SMA" && n >= 31) {
            auto diff = [&](int end) {
                double d = 0;
                for (int j = 1; j <= 30; ++j)
                    d += (j <= 10 ? 2 : -1) * prices[end - j];
                return d;
            };
            enter = diff(n - 1) <= 0 && diff(n) > 0;
        } else if (cfg.rule == "RSI" && n >= 15) {
            double up = 0, down = 0;
            for (auto j = n - 14; j < n; ++j) {
                double dx = prices[j] - prices[j - 1];
                up += std::max(dx, 0.0);
                down += std::max(-dx, 0.0);
            }
            enter = 100 * up < 30 * (up + down);
        } else if (cfg.rule == "Bollinger" && n >= 20) {
            double sum = 0, deviation = 0;
            for (auto j = n - 20; j < n; ++j)
                sum += prices[j];
            for (auto j = n - 20; j < n; ++j)
                deviation += std::pow(prices[j] - sum / 20, 2);
            enter = p < sum / 20 - 2 * std::sqrt(deviation / 20);
        }
        out[i] = enter && bar.volume > 0;
    }
}

// The daily loader permits only leading zeros before a listing. With three
// nonzero prior closes each day can therefore be evaluated independently.
// Keep the scalar symbol-by-symbol evaluator as a separate correctness oracle.
using Mask = std::uint64_t;
template <bool robust>
void scan_days(const Session &session, std::vector<Mask> &masks, std::size_t workers) {
    const auto &days = session.groups;
    const auto blocks = std::min(days.size(), workers * 8);
    run_blocks(workers, blocks, [&](std::size_t, std::size_t block) {
        const auto begin = std::max<std::size_t>(robust ? 31 : 3, block * days.size() / blocks);
        const auto end = (block + 1) * days.size() / blocks;
        for (auto i = begin; i < end; ++i) {
            const auto &today = days[i].bars;
            const auto &a = days[i - 3].bars;
            const auto &b = days[i - 2].bars;
            const auto &c = days[i - 1].bars;
            Mask buys = 0;
            for (std::size_t j = 0; j < today.size(); ++j) {
                const History h{{a[j].close, b[j].close, c[j].close}, 3};
                const auto checks = evaluate(today[j], h);
                bool hit = a[j].close && checks.breakout && checks.liquid && checks.bullish;
                if constexpr (robust)
                    hit = hit && days[i - 31].bars[j].close && robust_breakout(session, i, today[j]);
                buys |= Mask(hit) << j;
            }
            masks[i] = buys;
        }
    });
}

Result replay(const Config &cfg, const Session &session, int workers, bool optimized) {
    const bool packed = optimized && (cfg.rule == "Breakout" || cfg.rule == "Robust");
    std::vector<Signals> entries;
    std::vector<Mask> masks;
    if (packed) {
        masks.resize(cfg.days);
        if (cfg.rule == "Robust")
            scan_days<true>(session, masks, workers);
        else
            scan_days<false>(session, masks, workers);
    } else {
        entries.assign(cfg.n, Signals(cfg.days));
        run_blocks(workers, cfg.n, [&](auto, auto s) { signals(session, cfg, entries[s], s); });
    }

    Result r;
    r.curve.reserve(cfg.days);
    r.trades.reserve(cfg.days);
    std::vector<Trade> held(cfg.n);
    int positions = 0;
    Paise cash = cfg.capital, peak = cash;
    const Paise budget = cfg.capital * cfg.allocation / 100;
    auto bps = [](Paise amount, int rate) { return (amount * rate + 5000) / 10000; };
    for (int day = 0; day < cfg.days; ++day) {
        if (r.stopped >= 0 && positions == 0) {
            // No open positions and no more entries. The remaining marks are cash.
            r.curve.resize(cfg.days, cash);
            break;
        }
        const auto &bars = session.groups[day].bars;
        for (int s = 0; s < cfg.n; ++s) {
            auto &trade = held[s];
            if (!trade.qty || day != trade.exit)
                continue;
            trade.sell = bars[s].open - bps(bars[s].open, cfg.slip);
            auto amount = trade.sell * trade.qty;
            auto fee = bps(amount, cfg.fee);
            cash += amount - fee;
            trade.costs += fee;
            trade.net = (trade.sell - trade.buy) * trade.qty - trade.costs;
            r.trades.push_back(trade);
            trade = {};
            --positions;
        }
        if (day > 0 && day + cfg.hold < cfg.days && r.stopped < 0) {
            auto enter = [&](int s) {
                if (held[s].qty)
                    return;
                auto fill = bars[s].open + bps(bars[s].open, cfg.slip);
                if (!fill)
                    throw std::runtime_error("Missing opening price");
                auto qty = budget * 10000 / (fill * (10000 + cfg.fee));
                auto cost = fill * qty, fee = bps(cost, cfg.fee);
                if (!qty || cost + fee > cash || positions >= cfg.limit) {
                    ++r.skipped;
                    return;
                }
                held[s] = {s, day, day + cfg.hold, qty, fill, 0, fee, 0};
                cash -= cost + fee;
                ++positions;
            };
            if (packed) {
                // Ascending bit order preserves the original cash priority.
                for (auto mask = masks[day - 1]; mask; mask &= mask - 1)
                    enter(std::countr_zero(mask));
            } else {
                for (int s = 0; s < cfg.n; ++s)
                    if (entries[s][day - 1])
                        enter(s);
            }
        }
        Paise equity = cash;
        for (int s = 0; s < cfg.n; ++s)
            equity += held[s].qty * bars[s].close;
        r.curve.push_back(equity);
        peak = std::max(peak, equity);
        if (r.stopped < 0 && (peak - equity) * 100 >= cfg.halt * peak)
            r.stopped = day;
    }
    return r;
}

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    Config c{};
    if (!(std::cin >> c.n >> c.days >> c.workers >> c.hold >> c.fee >> c.slip >> c.allocation >>
          c.limit >> c.halt >> c.trials >> c.capital >> c.rule) ||
        c.n < 1 || c.n > 50 || c.days < 3 || c.days > 4000 || c.workers < 1 || c.workers > 8 ||
        c.hold < 1 || c.hold > 60 || c.fee < 0 || c.fee > 200 || c.slip < 0 || c.slip > 200 ||
        c.allocation < 1 || c.allocation > 100 || c.limit < 1 || c.limit > 50 || c.halt < 1 ||
        c.halt > 100 || c.trials < 1 || c.trials > 31 || c.capital < 100 || c.capital > 10000000000LL)
        return 2;
    Session session;
    std::vector<bool> listed(c.n);
    for (int i = 0; i < c.days; ++i) {
        auto &g = session.groups.emplace_back();
        for (int s = 0; s < c.n; ++s) {
            Bar b{};
            b.symbol = s;
            if (!(std::cin >> b.open >> b.close >> b.volume) || b.open < 0 || b.close < 0 ||
                b.open > 1000000000 || b.close > 1000000000 || b.volume < 0 || (!b.open) != (!b.close) ||
                (listed[s] && !b.open))
                return 3;
            if (b.open)
                listed[s] = true;
            g.bars.push_back(b);
        }
    }
    Result result;
    std::cout << "{\"timings\":[";
    for (int i = 0; i < c.trials; ++i) {
        Result pair[2];
        long long ns[2]{};
        for (int round = 0; round < 2; ++round) {
            int k = (round + i) % 2;
            auto begin = Clock::now();
            pair[k] = replay(c, session, k ? c.workers : 1, k != 0);
            ns[k] = std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - begin).count();
        }
        if (pair[0] != pair[1])
            return 4;
        result = std::move(pair[0]);
        std::cout << (i ? ",[" : "[") << ns[0] << "," << ns[1] << "]";
    }
    std::cout << "],\"skipped\":" << result.skipped << ",\"stopped\":" << result.stopped
              << ",\"curve\":[";
    for (int i = 0; i < c.days; ++i)
        std::cout << (i ? "," : "") << result.curve[i];
    std::cout << "],\"trades\":[";
    bool first = true;
    for (const auto &t : result.trades) {
        std::cout << (first ? "[" : ",[") << t.id << "," << t.day << "," << t.exit << "," << t.qty << ","
                  << t.buy << "," << t.sell << "," << t.costs << "," << t.net << "]";
        first = false;
    }
    std::cout << "]}\n";
}
