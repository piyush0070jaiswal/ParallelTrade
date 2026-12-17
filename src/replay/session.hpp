#pragma once

#include "domain/market.hpp"

#include <iosfwd>
#include <optional>
#include <stdexcept>
#include <string_view>

namespace paralleltrade {

struct InputError : std::runtime_error {
    using std::runtime_error::runtime_error;
};

struct Options {
    std::vector<std::string> symbols;  // Empty means infer from the full file.
    std::optional<Minute> start;
    int minutes = 0;  // Zero means infer both boundaries.
    std::size_t buffer_budget = 512ULL * 1024 * 1024;
};

Minute parse_minute(std::string_view text);
std::string timestamp(Minute time);
Session load_session(std::istream& input, const Options& options = {});

// Only the open price crosses the open boundary. The next group begins after
// every close in this group, even when the two event times coincide.
template<class OnOpen, class OnClose>
void replay(const Session& session, OnOpen on_open, OnClose on_close) {
    for (const auto& group : session.groups) {
        for (const Bar& bar : group.bars)
            on_open(group.start, bar.symbol, bar.open);
        const auto end = group.start + std::chrono::minutes{1};
        for (const Bar& bar : group.bars)
            on_close(end, bar);
    }
}

void write_events(const Session& session, std::ostream& output);
} // namespace paralleltrade
