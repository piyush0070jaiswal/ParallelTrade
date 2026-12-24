#pragma once
#include "domain/market.hpp"

#include <functional>
#include <stop_token>
#include <string_view>

namespace paralleltrade {
enum class Mode { serial, pool, partition, dag, adaptive, precompute };

inline std::string_view mode_name(Mode mode) {
    switch (mode) {
        case Mode::pool: return "pool";
        case Mode::partition: return "partition";
        case Mode::dag: return "dag";
        case Mode::precompute: return "precompute";
        case Mode::adaptive: return "adaptive";
        default: return "serial";
    }
}

// Optional experimental load. One deterministic calculation per symbol in every mode.
// A local volatile sink prevents dead-code elimination without shared writes.
inline void cpu_load(std::uint32_t x, int rounds) {
    for (int i=0; i<rounds; ++i) {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
    }
    [[maybe_unused]] volatile std::uint32_t sink = x;
}

struct Execution {
    bool robust = false;
    int pace_us = 0, stress_rounds = 0;
    Mode mode = Mode::serial;
    std::size_t workers = 1;
    std::size_t capacity = 4096;
    bool trace = false;
    bool stealing = true;
    // Nonzero values are explicit, controlled scheduling experiments.
    std::int64_t estimate_ns = 0, dispatch_ns = 0;
    std::size_t trace_budget = 512ULL * 1024 * 1024;
    std::stop_token stop;
    std::function<void(std::size_t, SymbolId, std::size_t)> node_hook;
    // Optional test observer: group, symbol, whether evaluation just completed.
    std::function<void(std::size_t, SymbolId, bool)> hook;
    bool (*interrupted)() = nullptr;
};

using Clock = std::chrono::steady_clock;
inline std::int64_t ns_since(Clock::time_point start) {
    return std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now()-start).count();
}

// Monotonic per-thread CPU counter for diagnostic traces only.
std::int64_t thread_ns();

struct Task {
    std::size_t group, first, stride, worker, depth;
    std::int64_t enqueue_ns, start_ns, end_ns;
    std::size_t node = 0;
    std::int64_t ready_ns = 0, cpu_ns = -1;
    Paise value = -1;
    bool local = false, stolen = false;
    std::size_t owner = 0;
    std::int64_t stolen_ns = 0;
    std::size_t span = 0; // explicit width for contiguous batches
};

struct Policy {
    std::string_view choice, reason;
    std::int64_t estimate_ns = 0, dispatch_ns = 0, observed_ns = 0;
    std::size_t jobs = 0, offset = 0, peak = 0, attempts = 0, stolen = 0;
};

struct Measurements {
    bool robust = false;
    int pace_us = 0, stress_rounds = 0;
    std::vector<Policy> policy;
    std::int64_t dispatch_ns = 0;
    bool stealing = false, controlled = false;
    Mode mode = Mode::serial;
    std::size_t workers = 1, capacity = 0, peak_queue = 0, waits = 0;
    std::int64_t producer_wait_ns = 0, elapsed_ns = 0;
    double cpu_seconds = 0;
    std::uint64_t peak_rss_bytes = 0;
    std::vector<std::int64_t> latency_ns;
    std::vector<Task> tasks;
};
} // namespace paralleltrade
