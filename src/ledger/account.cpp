#include "ledger/account.hpp"

#include <limits>
#include <stdexcept>

namespace paralleltrade {
namespace {
Paise total(Paise price) {
    if (price <= 0 || price > std::numeric_limits<Paise>::max() / quantity)
        throw std::overflow_error("invalid trade value in paise");
    return price * quantity;
}

Paise add(Paise a, Paise b) {
    if ((b > 0 && a > std::numeric_limits<Paise>::max() - b) ||
        (b < 0 && a < std::numeric_limits<Paise>::min() - b))
        throw std::overflow_error("account balance overflow in paise");
    return a + b;
}

std::string_view reject_reason(Paise cost, Paise available) {
    if (cost > entry_cap) return "entry_cap";
    if (cost > available) return "insufficient_cash";
    return {};
}
} // namespace

void Account::record(Minute time, SymbolId id, std::string_view event,
                     std::string_view reason, Paise price, Paise pnl) {
    if (reserved_ < 0 || cash_ < reserved_)
        throw std::logic_error("invalid cash or reservation balance");
    result_.ledger.push_back({time, id, slots_[id].order, event, reason,
                              price, cash_, reserved_, pnl});
}

void Account::exit(Minute time, SymbolId id, Paise open) {
    auto& slot = slots_[id];
    if (slot.state != State::exiting) return;
    const auto proceeds = total(open);
    const auto profit = proceeds - total(slot.price);
    cash_ = add(cash_, proceeds);
    realized_ = add(realized_, profit);
    record(time, id, "SELL_FILL", "next_open", open, profit);
    slot = {};
}

void Account::enter(Minute time, SymbolId id, Paise open) {
    auto& slot = slots_[id];
    if (slot.state != State::reserved) return;
    // Release only this order's estimate. Other outstanding orders retain priority.
    const auto cost = total(open);
    reserved_ -= total(slot.price);
    record(time, id, "RELEASE", "open_recheck", slot.price);
    const auto reason = reject_reason(cost, cash_ - reserved_);
    if (!reason.empty()) {
        record(time, id, "REJECT", reason, open);
        slot = {};
        return;
    }
    cash_ -= cost;
    slot.state = State::held;
    slot.price = open;
    record(time, id, "BUY_FILL", "next_open", open);
}

Decision Account::commit(Minute time, const Bar& bar, const Checks& checks, bool can_enter) {
    auto& slot = slots_[bar.symbol];
    if (slot.state == State::held) {
        slot.state = State::exiting;
        record(time, bar.symbol, "SCHEDULE_EXIT", "holding_period", bar.close);
        return {checks, "SELL", "holding_period", slot.order};
    }
    if (slot.state != State::flat) throw std::logic_error("pending order at close");
    if (const auto reason = checks.hold_reason(); !reason.empty())
        return {checks, "HOLD", reason, 0};
    if (!can_enter) return {checks, "HOLD", "session_cutoff", 0};

    const auto order = next_id_++;
    const auto cost = total(bar.close);
    const auto reason = reject_reason(cost, cash_ - reserved_);
    slot.order = order;
    if (reason.empty()) {
        slot.state = State::reserved;
        slot.price = bar.close;
        reserved_ = add(reserved_, cost);
        record(time, bar.symbol, "RESERVE", "breakout", bar.close);
    } else {
        record(time, bar.symbol, "REJECT", reason, bar.close);
        slot = {};
    }
    // Keep the strategy's BUY signal even when the ledger rejects the request.
    return {checks, "BUY", "breakout", order};
}

Portfolio Account::mark(const Group& group) const {
    Portfolio p{group.start + std::chrono::minutes{1}, cash_, reserved_,
                realized_, 0, cash_, 0, 0};
    Paise reserved_check = 0;
    for (const auto& bar : group.bars) {
        const auto& slot = slots_[bar.symbol];
        if (slot.state == State::reserved) {
            reserved_check = add(reserved_check, total(slot.price));
            ++p.pending;
        } else if (slot.state == State::exiting) {
            ++p.pending;
            ++p.positions;
            const auto value = total(bar.close);
            p.value = add(p.value, value);
            p.unrealized = add(p.unrealized, value - total(slot.price));
        } else if (slot.state == State::held) {
            throw std::logic_error("missing scheduled exit");
        }
    }
    if (reserved_check != reserved_ || p.value - result_.initial_cash != add(realized_, p.unrealized))
        throw std::logic_error("portfolio does not reconcile");
    return p;
}
} // namespace paralleltrade
