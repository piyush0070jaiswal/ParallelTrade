#include "scheduler/graph.hpp"

#include <map>
#include <set>
#include <stdexcept>

namespace paralleltrade {
Graph compile_graph(std::vector<NodeSpec> nodes) {
    const auto size = nodes.size();
    if (!size || size > max_nodes) throw std::invalid_argument("graph size must be 1-64");
    const std::set<std::string> external{"history", "open", "close", "volume"};
    std::set<std::string> names;
    std::map<std::string, std::size_t> producer;
    for (std::size_t i = 0; i < size; ++i) {
        const auto& node = nodes[i];
        if (node.name.empty() || !names.insert(node.name).second)
            throw std::invalid_argument("empty or duplicate node name: " + node.name);
        if (node.output.empty() || external.contains(node.output) ||
            !producer.emplace(node.output, i).second)
            throw std::invalid_argument("invalid or duplicate producer for " + node.output);
    }
    Graph graph;
    graph.nodes = std::move(nodes);
    graph.parents.resize(size);
    graph.children.resize(size);
    std::vector<std::size_t> pending(size);
    for (std::size_t i = 0; i < size; ++i) {
        const auto& node = graph.nodes[i];
        std::set<std::string> seen;
        for (const auto& input : node.inputs) {
            if (!seen.insert(input).second)
                throw std::invalid_argument(node.name + ": duplicate input " + input);
            if (external.contains(input)) continue;
            auto it = producer.find(input);
            if (it == producer.end())
                throw std::invalid_argument(node.name + ": missing producer for " + input);
            graph.parents[i].push_back(it->second);
            graph.children[it->second].push_back(i);
        }
        pending[i] = graph.parents[i].size();
        if (!pending[i]) graph.roots.push_back(i);
    }
    // Topological validation leaves declaration indices stable for traces.
    graph.order = graph.roots;
    for (std::size_t pos = 0; pos < graph.order.size(); ++pos) {
        for (auto child : graph.children[graph.order[pos]])
            if (--pending[child] == 0) graph.order.push_back(child);
    }
    if (graph.order.size() != size) {
        std::string message = "cycle, unresolved nodes:";
        for (std::size_t i = 0; i < size; ++i)
            if (pending[i]) message += " " + graph.nodes[i].name;
        throw std::invalid_argument(message);
    }
    return graph;
}

const Graph& breakout_graph() {
    static const Graph graph = compile_graph({
        {"prior_max", {"history"}, "maximum_p",
            [](const Bar&, const History& h, Features& f, Checks&) -> Paise {
                f.maximum = prior_maximum(h);
                return f.maximum.value_or(-1);
            }},
        {"above_open", {"close","open"}, "bullish",
            [](const Bar& b, const History&, Features& f, Checks&) -> Paise {
                f.bullish = above_open(b);
                return f.bullish;
            }},
        {"volume_check", {"volume"}, "liquid",
            [](const Bar& b, const History&, Features& f, Checks&) -> Paise {
                f.liquid = volume_ok(b);
                return f.liquid;
            }},
        {"above_prior", {"close","maximum_p"}, "breakout",
            [](const Bar& b, const History&, Features& f, Checks&) -> Paise {
                f.breakout = above_prior(b, f.maximum);
                return f.maximum ? Paise(f.breakout) : -1;
            }},
        {"combine", {"history","breakout","bullish","liquid"}, "entry_signal",
            [](const Bar&, const History& h, Features& f, Checks& result) -> Paise {
                result = {h, f.breakout, f.bullish, f.liquid};
                return result.hold_reason().empty();
            }}
    });
    return graph;
}
} // namespace paralleltrade
