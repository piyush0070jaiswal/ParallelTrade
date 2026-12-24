#pragma once
#include <algorithm>
#include <future>
#include <vector>

namespace paralleltrade {
// Each worker owns one disjoint range. The caller handles range zero.
// Async futures join during unwinding, including partial launch failures.
template<class F>
void parallel_ranges(std::size_t count, std::size_t workers, F fn) {
    workers = std::min(workers, count);
    auto run = [&](std::size_t id) {
        fn(id, count * id / workers, count * (id+1) / workers);
    };
    std::vector<std::future<void>> jobs;
    for (std::size_t id = 1; id < workers; ++id)
        jobs.push_back(std::async(std::launch::async, run, id));
    if (workers) run(0);
    for (auto& job : jobs) job.get();
}
} // namespace paralleltrade
