#include "simulation/batch.hpp"
#include "scheduler/ranges.hpp"
#include <stdexcept>

namespace paralleltrade {
std::vector<Result> simulate_batch(const Session& session, const std::vector<Paise>& cash,
                                   std::size_t workers, const Execution& serial) {
    if (!workers || workers > 256 || serial.mode != Mode::serial || serial.workers != 1 ||
        serial.trace || serial.pace_us || serial.hook || serial.node_hook)
        throw std::invalid_argument("batch requires 1-256 workers and untraced serial accounts");
    if (cash.empty()) return {};
    if (std::ranges::any_of(cash, [](Paise x) { return x < 0; }))
        throw std::invalid_argument("negative balance");
    // Base storage budget. Ledger records and account scratch space are additional.
    constexpr auto bytes = sizeof(Decision) + sizeof(std::int64_t);
    if (session.groups.empty() || session.symbols.empty() ||
        session.groups.size() > serial.trace_budget / bytes / cash.size() / session.symbols.size())
        throw std::invalid_argument("empty session or batch exceeds --budget-mib");
    std::vector<Result> results(cash.size());
    parallel_ranges(cash.size(), workers, [&](auto, auto first, auto end) {
        for (auto i = first; i < end; ++i)
            results[i] = simulate(session, cash[i], serial);
    });
    return results;
}
} // namespace paralleltrade
