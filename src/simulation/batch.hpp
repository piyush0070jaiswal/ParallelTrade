#pragma once
#include "simulation/serial.hpp"

namespace paralleltrade {
// One independent account per starting balance. Results retain input order.
std::vector<Result> simulate_batch(const Session&, const std::vector<Paise>&,
                                   std::size_t workers, const Execution& serial = {});
} // namespace paralleltrade
