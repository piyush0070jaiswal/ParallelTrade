#pragma once

#include <chrono>
#include <cstdint>
#include <string>
#include <vector>

namespace paralleltrade {

// Every input uses the same fixed IST offset. No host time zone conversions.
using Minute = std::chrono::local_time<std::chrono::minutes>;
using Paise = std::int64_t;
using SymbolId = std::size_t;  // Index into Session::symbols and each group's bars.

struct Bar {
    SymbolId symbol;
    Paise open, high, low, close;
    std::int64_t volume;
};

struct Group {
    Minute start;
    std::vector<Bar> bars;
};

struct Session {
    std::vector<std::string> symbols;
    std::vector<Group> groups;
};
} // namespace paralleltrade
