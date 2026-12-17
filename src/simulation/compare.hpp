#pragma once

#include <filesystem>
#include <string>

namespace paralleltrade {
struct Comparison {
    bool matched;
    std::string report;
};
Comparison compare_runs(const std::filesystem::path& reference,
                        const std::filesystem::path& candidate);
} // namespace paralleltrade
