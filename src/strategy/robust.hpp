#pragma once
#include "strategy/breakout.hpp"

namespace paralleltrade {
// Strictly prior data. Prices are positive, so differences fit in signed paise.
// Compare to twice the median absolute deviation without multiplying large prices.
inline bool robust_breakout(const Session& session, std::size_t minute, const Bar& bar) {
    constexpr std::size_t window = 31;
    if (minute < window) return false;
    std::array<Paise, window> prices;
    for (std::size_t i = 0; i < window; ++i)
        prices[i] = session.groups[minute - 1 - i].bars[bar.symbol].close;
    const auto mid = prices.begin() + window/2;
    std::nth_element(prices.begin(), mid, prices.end());
    const Paise median = *mid;
    for (auto& v : prices) v = v > median ? v - median : median - v;
    std::nth_element(prices.begin(), mid, prices.end());
    const auto delta = bar.close - median;
    return delta > *mid && delta - *mid > *mid;
}
} // namespace paralleltrade
