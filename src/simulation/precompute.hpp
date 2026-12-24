#pragma once
#include "simulation/serial.hpp"

namespace paralleltrade {
class Account;
// Pre-fill independent decisions, then reconcile against one ordered account.
void precompute(const Session&, const Execution&, Result&, Account&, Clock::time_point);
} // namespace paralleltrade
