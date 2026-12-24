#pragma once

#include "domain/market.hpp"

#include <algorithm>
#include <array>
#include <string_view>
#include <optional>

namespace paralleltrade {
inline constexpr std::int64_t min_volume = 500;

struct History {
    std::array<Paise, 3> prices{};
    std::size_t count = 0;

    void append(Paise close) {
        if (count == prices.size()) {
            prices[0] = prices[1];
            prices[1] = prices[2];
            prices[2] = close;
        } else {
            prices[count++] = close;
        }
    }
    bool operator==(const History&) const = default;
};

struct Checks {
    History history;
    bool breakout, bullish, liquid;
    bool confirmed = true;

    std::string_view hold_reason() const {
        if (history.count < history.prices.size()) return "warmup";
        if (!breakout) return "no_breakout";
        if (!bullish) return "not_bullish";
        if (!liquid) return "low_volume";
        if (!confirmed) return "robust_filter";
        return {};
    }
    bool operator==(const Checks&) const = default;
};

inline std::optional<Paise> prior_maximum(const History& prior) {
    if (prior.count != prior.prices.size()) return std::nullopt;
    return std::ranges::max(prior.prices);
}
inline bool above_open(const Bar& bar) { return bar.close > bar.open; }
inline bool volume_ok(const Bar& bar) { return bar.volume >= min_volume; }
inline bool above_prior(const Bar& bar, std::optional<Paise> maximum) {
    return maximum && bar.close > *maximum;
}

// All schedulers use the same calculations and the same three completed closes.
inline Checks evaluate(const Bar& bar, const History& prior) {
    return {prior, above_prior(bar, prior_maximum(prior)), above_open(bar), volume_ok(bar)};
}
} // namespace paralleltrade
