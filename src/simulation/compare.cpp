#include "simulation/compare.hpp"

#include <algorithm>
#include <fstream>
#include <map>
#include <stdexcept>
#include <vector>

namespace paralleltrade {
namespace {
namespace fs = std::filesystem;

// The engine's canonical CSV format has no quotes, commas or newlines in fields.
std::vector<std::string> split(const std::string& s) {
    std::vector<std::string> fields;
    std::size_t start = 0;
    for (;;) {
        const auto comma = s.find(',', start);
        fields.push_back(s.substr(start, comma-start));
        if (comma == s.npos) return fields;
        start = comma + 1;
    }
}

std::ifstream open(const fs::path& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("missing or unreadable: " + path.string());
    in.exceptions(std::ios::badbit);
    return in;
}

using Fields = std::map<std::string, std::string>;
Fields metadata(const fs::path& path) {
    auto file = open(path);
    std::string header, row, extra;
    if (!std::getline(file, header) || !std::getline(file, row) || std::getline(file, extra))
        throw std::runtime_error("invalid metadata: " + path.string());
    const auto names = split(header), values = split(row);
    if (names.size() != values.size()) throw std::runtime_error("metadata width mismatch");
    Fields fields;
    for (std::size_t i = 0; i < names.size(); ++i) fields.emplace(names[i], values[i]);
    return fields;
}

void require_complete(const fs::path& path) {
    auto file = open(path / "status.txt");
    std::string status;
    std::getline(file, status);
    if (status != "complete" || path.lexically_normal().filename().string().ends_with(".partial"))
        throw std::runtime_error("incomplete run: " + path.string());
}

Comparison mismatch(std::string file, std::size_t event, std::string field,
                    std::string expected, std::string actual) {
    return {false, "MISMATCH " + file + " event " + std::to_string(event) +
                   " field " + field + " expected '" + expected + "' actual '" + actual +
                   "' (excluded from speedup)"};
}
} // namespace

Comparison compare_runs(const fs::path& reference, const fs::path& candidate) {
    require_complete(reference);
    require_complete(candidate);
    const auto config = metadata(reference / "config.csv");
    const auto other = metadata(candidate / "config.csv");
    const auto base = metadata(reference / "metrics.csv");
    const auto run = metadata(candidate / "metrics.csv");
    if (config.at("mode") != "serial" || base.at("mode") != "serial")
        throw std::runtime_error("reference must be serial");
    if (other.at("mode") != run.at("mode") ||
        (other.at("mode") != "serial" && other.at("mode") != "pool" && other.at("mode") != "partition" &&
         other.at("mode") != "precompute" && other.at("mode") != "dag" && other.at("mode") != "adaptive"))
        throw std::runtime_error("inconsistent candidate mode");
    if (config.size() != other.size()) throw std::runtime_error("incompatible configurations");
    for (const auto& [key,value] : config)
        if (key != "mode" && value != other.at(key))
            return mismatch("config.csv", 1, key, value, other.at(key));
    for (auto key : {"input_fnv64", "samples"})
        if (base.at(key) != run.at(key))
            return mismatch("metrics.csv", 1, key, base.at(key), run.at(key));

    for (const std::string file : {"decisions.csv", "ledger.csv", "trades.csv", "portfolio.csv"}) {
        auto a = open(reference / file), b = open(candidate / file);
        std::string left, right;
        if (!std::getline(a, left) || !std::getline(b, right) || left.empty() || left != right)
            return mismatch(file, 0, "header", left, right);
        const auto header = split(left);
        std::size_t rows = 0;
        for (;;) {
            const bool has_a = bool(std::getline(a, left));
            const bool has_b = bool(std::getline(b, right));
            if (has_a != has_b)
                return mismatch(file, rows+1, "record", has_a ? left : "<EOF>", has_b ? right : "<EOF>");
            if (!has_a) break;
            ++rows;
            if (left == right && std::size_t(std::ranges::count(left, ','))+1 == header.size()) continue;
            const auto expected = split(left), actual = split(right);
            if (expected.size() != header.size() || actual.size() != header.size())
                return mismatch(file, rows, "field_count", std::to_string(header.size()),
                                std::to_string(actual.size()));
            for (std::size_t i = 0; i < header.size(); ++i)
                if (expected[i] != actual[i])
                    return mismatch(file, rows, header[i], expected[i], actual[i]);
        }
        if ((file == "decisions.csv" && std::to_string(rows) != base.at("samples")) ||
            (file == "portfolio.csv" && std::to_string(rows) != config.at("minutes")))
            throw std::runtime_error("incomplete " + file);
    }
    const bool traced = base.at("trace") != "0" || run.at("trace") != "0";
    return {true, "MATCH serial vs " + run.at("mode") + " (" + base.at("samples") +
                  " decisions, ledger, trades and portfolio)" +
                  (traced ? " traced, excluded from speedup" :
                   run.contains("controlled") && run.at("controlled") == "1" ? " controlled, excluded from speedup" : "")};
}
} // namespace paralleltrade
