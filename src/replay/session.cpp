#include "replay/session.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <format>
#include <istream>
#include <map>
#include <set>

namespace paralleltrade {
using namespace std::chrono;

namespace {
constexpr std::string_view header = "start_ist,symbol,open_p,high_p,low_p,close_p,volume";
constexpr std::size_t max_line = 4096;
using Fields = std::array<std::string_view, 7>;

struct SourceBar {
    Bar bar;
    std::size_t line;
};
using Rows = std::map<std::string, SourceBar>;
using Minutes = std::map<Minute, Rows>;
using Symbols = std::set<std::string>;

std::string location(std::size_t line, Minute time) {
    return std::format("line {} [{}] ", line, timestamp(time));
}

Fields split(std::string_view row) {
    Fields fields;
    for (std::size_t i = 0; i < fields.size(); ++i) {
        const auto comma = row.find(',');
        const bool last_field = i + 1 == fields.size();
        if ((comma == row.npos) != last_field)
            throw InputError("expected 7 fields");
        fields[i] = row.substr(0, comma);
        if (comma != row.npos) row.remove_prefix(comma + 1);
    }
    return fields;
}

void check_symbol(std::string_view symbol) {
    constexpr std::string_view allowed =
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-&";
    if (symbol.empty() || symbol.size() > 64 || symbol.find_first_not_of(allowed) != symbol.npos)
        throw InputError("invalid symbol (expected 1-64 letters, digits or . _ - &)");
}

std::int64_t number(std::string_view text, std::string_view field, bool allow_zero = false) {
    std::int64_t result{};
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, result);
    if (parsed.ec != std::errc{} || parsed.ptr != end || text.starts_with('-') ||
        (!allow_zero && result == 0))
        throw InputError(std::format("{} must be a {} 64-bit integer", field,
                                     allow_zero ? "nonnegative" : "positive"));
    return result;
}

Bar parse_bar(const Fields& fields) {
    Bar bar{0, number(fields[2], "open_p"), number(fields[3], "high_p"),
            number(fields[4], "low_p"), number(fields[5], "close_p"),
            number(fields[6], "volume", true)};
    if (bar.high < std::max(bar.open, bar.close))
        throw InputError("high_p below open_p or close_p");
    if (bar.low > std::min(bar.open, bar.close))
        throw InputError("low_p above open_p or close_p");
    return bar;
}

void add_row(std::string_view row, std::size_t line, const Options& opt,
             Symbols& symbols, Minutes& groups) {
    const auto fields = split(row);
    const auto time = parse_minute(fields[0]);
    const std::string symbol(fields[1]);
    try {
        check_symbol(symbol);
        if (!groups.empty() && floor<days>(time) != floor<days>(groups.begin()->first))
            throw InputError("all bars must start on the same day");
        if (opt.start && (time < *opt.start || time >= *opt.start + minutes{opt.minutes}))
            throw InputError("minute outside configured session");
        if (!opt.symbols.empty() && !symbols.contains(symbol))
            throw InputError("unexpected symbol");
        const auto bar = parse_bar(fields);
        auto [it, added] = groups[time].emplace(symbol, SourceBar{bar, line});
        if (!added)
            throw InputError(std::format("duplicate symbol and minute (first on line {})",
                                         it->second.line));
        symbols.insert(symbol);
    } catch (const InputError& error) {
        throw InputError(std::format("[{} {}] {}", fields[0], symbol, error.what()));
    }
}

Session ordered_session(const Options& opt, const Symbols& symbols, const Minutes& groups) {
    const auto start = opt.start.value_or(groups.begin()->first);
    const auto end = opt.start ? start + minutes{opt.minutes} : groups.rbegin()->first + minutes{1};
    Session session;
    session.symbols.assign(symbols.begin(), symbols.end());
    session.groups.reserve((end - start).count());
    auto it = groups.begin();
    for (auto time = start; time < end; time += minutes{1}, ++it) {
        if (it == groups.end() || it->first != time) {
            const auto context = it == groups.end() ? "end of file" :
                "before line " + std::to_string(it->second.begin()->second.line);
            throw InputError(context + ": missing minute " + timestamp(time));
        }
        const auto& rows = it->second;
        if (rows.size() != symbols.size()) {
            for (const auto& symbol : symbols) {
                if (!rows.contains(symbol))
                    throw InputError(location(rows.begin()->second.line, time) +
                                     "missing symbol " + symbol);
            }
        }
        Group group{time, {}};
        group.bars.reserve(rows.size());
        // Both the dictionary and each complete minute are in lexical order.
        for (const auto& [symbol, source] : rows) {
            Bar bar = source.bar;
            bar.symbol = group.bars.size();
            group.bars.push_back(bar);
        }
        session.groups.push_back(std::move(group));
    }
    return session;
}
} // namespace

Minute parse_minute(std::string_view text) {
    const auto invalid = [&] {
        return InputError(std::format("invalid start_ist '{}', expected YYYY-MM-DDTHH:MM:00+05:30", text));
    };
    if (text.size() != 25 || text[4] != '-' || text[7] != '-' || text[10] != 'T' ||
        text[13] != ':' || text.substr(16) != ":00+05:30")
        throw invalid();
    const auto digits = [&](std::size_t pos, std::size_t count) {
        unsigned value{};
        const auto begin = text.data() + pos;
        const auto parsed = std::from_chars(begin, begin + count, value);
        if (parsed.ec != std::errc{} || parsed.ptr != begin + count) throw invalid();
        return value;
    };
    const year_month_day date{year{int(digits(0, 4))}, month{digits(5, 2)}, day{digits(8, 2)}};
    const auto h = digits(11, 2), m = digits(14, 2);
    if (!date.ok() || date.year() == year{0} || h > 23 || m > 59) throw invalid();
    return local_days{date} + hours{h} + minutes{m};
}

std::string timestamp(Minute time) {
    return std::format("{:%Y-%m-%dT%H:%M}:00+05:30", time);
}

Session load_session(std::istream& input, const Options& opt) {
    if ((!opt.start && opt.minutes != 0) || (opt.start &&
        (opt.minutes < 1 || opt.minutes > 1440 ||
         floor<days>(*opt.start) != floor<days>(*opt.start + minutes{opt.minutes - 1}))))
        throw InputError("start and minutes must specify a single-day session");

    // Conservative planning allowance for map nodes, short strings and packed
    // output while both representations coexist. This is not an RSS limit.
    constexpr std::size_t bytes_per_row = 512;
    const auto max_rows = opt.buffer_budget / bytes_per_row;
    if (opt.symbols.size() > max_rows)
        throw InputError("symbol list exceeds buffer budget");
    Symbols symbols;
    for (const auto& name : opt.symbols) {
        check_symbol(name);
        if (!symbols.insert(name).second) throw InputError("duplicate configured symbol " + name);
    }

    Minutes groups;
    std::array<char, max_line + 2> buffer;
    std::size_t line = 0;
    while (input.getline(buffer.data(), buffer.size())) {
        ++line;
        const auto length = static_cast<std::size_t>(input.gcount()) - (input.eof() ? 0 : 1);
        std::string_view row{buffer.data(), length};
        if (row.ends_with('\r')) row.remove_suffix(1);
        try {
            if (row.size() > max_line) throw InputError("row too long");
            if (line == 1) {
                if (row != header) throw InputError("expected header " + std::string(header));
                continue;
            }
            if (line - 1 > max_rows) throw InputError("input exceeds buffer budget");
            add_row(row, line, opt, symbols, groups);
        } catch (const InputError& error) {
            throw InputError(std::format("line {}: {}", line, error.what()));
        }
    }
    if (input.bad() || !input.eof())
        throw InputError(std::format("line {}: read failure or row too long", line + 1));
    if (!line) throw InputError("line 1: missing header");
    if (groups.empty()) throw InputError("line 2: no bars");
    return ordered_session(opt, symbols, groups);
}
} // namespace paralleltrade
