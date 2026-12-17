#pragma once
#include "scheduler/execution.hpp"
#include <algorithm>

namespace paralleltrade {
// Predictions are per whole symbol. A batch aims for two dispatch costs of
// useful work, with at most four jobs per worker to absorb imbalance.
inline Policy choose_policy(const Execution& options, std::size_t symbols,
                            std::int64_t estimate, std::int64_t measured) {
    Policy p;
    p.estimate_ns = options.estimate_ns ? options.estimate_ns : estimate;
    p.dispatch_ns = options.dispatch_ns ? options.dispatch_ns : measured;
    const double total = double(p.estimate_ns)*symbols;
    if (options.workers == 1 || !p.estimate_ns || total <= 2.0*p.dispatch_ns) {
        p.choice = "local";
        p.reason = options.workers == 1 ? "single_worker" :
                   !p.estimate_ns ? "initial_sample" : "below_dispatch_cost";
        p.jobs = 1;
    } else if (p.estimate_ns >= 8.0*p.dispatch_ns) {
        p.choice = "split";
        p.reason = "expensive_symbol";
        // Set the number of graph jobs from the compiled template at submission.
    } else {
        p.choice = "batch";
        p.reason = "amortize_dispatch";
        const auto target = std::max<std::size_t>(2, total / (2.0*p.dispatch_ns));
        p.jobs = std::min({symbols, target, options.workers * 4});
    }
    return p;
}
} // namespace paralleltrade
