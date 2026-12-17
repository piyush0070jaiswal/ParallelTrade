#pragma once

#include "strategy/breakout.hpp"
#include "scheduler/execution.hpp"

#include <filesystem>

namespace paralleltrade {
inline constexpr Paise default_cash = 10000000;
inline constexpr Paise entry_cap = 2000000;
inline constexpr std::int64_t quantity = 10;

struct Decision {
    Checks checks;
    std::string_view action, reason;
    std::size_t order; // Zero means no order. BUY and its timed exit share a trade ID.
    bool operator==(const Decision&) const = default;
};

struct LedgerEvent {
    Minute time;
    SymbolId symbol;
    std::size_t order;
    std::string_view event, reason;
    Paise price, cash, reserved, pnl;
    bool operator==(const LedgerEvent&) const = default;
};

struct Portfolio {
    Minute time;
    Paise cash, reserved, realized, unrealized, value;
    std::size_t positions, pending;
    bool operator==(const Portfolio&) const = default;
};

struct Result {
    Paise initial_cash;
    std::vector<Decision> decisions; // group-major, then ascending symbol
    std::vector<LedgerEvent> ledger;
    std::vector<Portfolio> portfolio;
    Measurements metrics;
};

Result simulate(const Session& session, Paise cash = default_cash, const Execution& options = {});
Result run_to_directory(const Session&, Paise, const Execution&, const std::filesystem::path&);
} // namespace paralleltrade
