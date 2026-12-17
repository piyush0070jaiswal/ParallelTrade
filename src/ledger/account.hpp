#pragma once

#include "simulation/serial.hpp"

namespace paralleltrade {

// Only the replay coordinator owns this state. Each slot can carry one trade.
class Account {
    enum class State { flat, reserved, held, exiting };
    struct Slot {
        State state = State::flat;
        std::size_t order = 0;
        Paise price = 0;
    };
    std::vector<Slot> slots_;
    Paise cash_, reserved_ = 0, realized_ = 0;
    Result& result_;
    std::size_t next_id_ = 1;

    void record(Minute time, SymbolId id, std::string_view event,
                std::string_view reason, Paise price, Paise pnl = 0);
public:
    explicit Account(std::size_t symbols, Result& result)
        : slots_(symbols), cash_(result.initial_cash), result_(result) {}

    void exit(Minute time, SymbolId id, Paise open);
    void enter(Minute time, SymbolId id, Paise open);
    Decision commit(Minute time, const Bar& bar, const Checks& checks, bool can_enter);
    Portfolio mark(const Group& group) const;
};
} // namespace paralleltrade
