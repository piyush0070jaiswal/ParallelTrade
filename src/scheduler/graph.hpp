#pragma once

#include "strategy/breakout.hpp"
#include <optional>

namespace paralleltrade {
inline constexpr std::size_t max_nodes = 64;

// Each member has exactly one producer. A dependent only reads it after join.
struct Features {
    std::optional<Paise> maximum;
    bool bullish = false, liquid = false, breakout = false;
};

struct NodeSpec {
    std::string name;
    std::vector<std::string> inputs;
    std::string output;
    // Return value is recorded in diagnostic traces. -1 means insufficient history.
    Paise (*compute)(const Bar&, const History&, Features&, Checks&) = nullptr;
};

struct Graph {
    std::vector<NodeSpec> nodes;
    std::vector<std::vector<std::size_t>> parents, children;
    std::vector<std::size_t> roots, order;
};

Graph compile_graph(std::vector<NodeSpec> nodes);
const Graph& breakout_graph();
} // namespace paralleltrade
