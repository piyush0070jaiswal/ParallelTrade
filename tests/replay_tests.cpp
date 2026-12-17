#include "replay/session.hpp"

#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>

using namespace paralleltrade;

namespace {
void check(bool condition, const std::string& message) {
    if (!condition) throw std::runtime_error(message);
}

Session load(const std::string& data, const Options& options = {}) {
    std::istringstream input(data);
    return load_session(input, options);
}

std::string replace(std::string data, const std::string& before, const std::string& after) {
    return data.replace(data.find(before), before.size(), after);
}

void reject(const std::string& data, std::string_view reason, const Options& options = {}) {
    try {
        load(data, options);
    } catch (const InputError& error) {
        check(std::string_view(error.what()).find(reason) != std::string_view::npos,
              "Expected " + std::string(reason) + ", got " + error.what());
        return;
    }
    throw std::runtime_error("Accepted invalid input, expected " + std::string(reason));
}

std::string render(const Session& session) {
    std::ostringstream out;
    write_events(session, out);
    return out.str();
}

void test(std::string_view name, const std::string& csv) {
    const auto header = csv.substr(0, csv.find('\n') + 1);
    const auto first = csv.substr(header.size(), csv.find('\n', header.size()) + 1 - header.size());
    if (name == "groups") {
        const auto s = load(csv);
        check(s.groups.size() == 6, "group count");
        check(s.symbols == std::vector<std::string>{"ALPHA", "BETA"}, "symbol order");
        for (const auto& g : s.groups) {
            check(g.bars.size() == 2 && g.bars[0].symbol == 0 && g.bars[1].symbol == 1,
                  "group order");
        }
        check(s.groups[3].bars[1].volume == 499, "BETA volume");
        check(s.groups[4].bars[0].open == 10225, "ALPHA price in paise");
    } else if (name == "events") {
        const auto s = load(csv);
        std::istringstream lines(render(s));
        std::string line;
        std::getline(lines, line);
        check(line == "time_ist,event,symbol,open_p,high_p,low_p,close_p,volume", "event header");
        for (int minute = 15; minute <= 20; ++minute) {
            for (int close : {0, 1}) {
                for (const auto& symbol : s.symbols) {
                    const auto prefix = "2026-12-15T09:" + std::to_string(minute + close)
                        + ":00+05:30," + (close ? "CLOSE," : "OPEN,") + symbol + ",";
                    check(bool(std::getline(lines, line)) && line.starts_with(prefix), prefix);
                    if (!close) check(line.ends_with(",,,,"), "future data at open");
                    if (close && minute == 18 && symbol == "ALPHA")
                        check(line == prefix + "10050,10240,10020,10200,540", "completed bar");
                }
            }
        }
        check(!std::getline(lines, line), "extra event");
    } else if (name == "ordering") {
        std::istringstream input(csv.substr(header.size()));
        std::string reversed, line;
        while (std::getline(input, line)) reversed = line + "\r\n" + reversed;
        check(render(load(header + reversed)) == render(load(csv)), "reverse row order or CRLF");
        check(render(load(csv.substr(0, csv.size()-1))) == render(load(csv)), "final newline");
    } else if (name == "malformed") {
        reject("", "header");
        reject(header, "no bars");
        reject(replace(csv, "low_p", "LOW"), "header");
        reject(csv + "\n", "line 14");
        reject(replace(csv, ",9950", ""), "7 fields");
        reject(replace(csv, ",9950", ",9950,"), "7 fields");
        reject(replace(csv, "ALPHA", ""), "symbol");
        reject(replace(csv, "ALPHA", "A A"), "symbol");
    } else if (name == "numbers") {
        for (auto value : {"", "1.5", "0x80", "-1", "12 ", "9223372036854775808"})
            reject(replace(csv, "9950", value), "open_p");
        reject(replace(csv, "610", "-1"), "volume");
        reject(replace(csv, "610", "12x"), "volume");
        load(replace(csv, "610", "0"));
    } else if (name == "prices") {
        reject(replace(csv, "9950", "0"), "open_p");
        reject(replace(csv, "10020", "9999"), "high_p");
        reject(replace(csv, "9930", "9960"), "low_p");
        reject(replace(csv, "10000", "10021"), "high_p");
        reject(replace(csv, "9950", "9929"), "low_p");
    } else if (name == "timestamps") {
        for (auto value : {"2026-02-29", "2026-13-01", "0000-01-01"})
            reject(replace(csv, "2026-12-15", value), "start_ist");
        for (auto value : {"24:00:00", "09:60:00", "09:15:01", "9:15:00"})
            reject(replace(csv, "09:15:00", value), "start_ist");
        reject(replace(csv, "+05:30", "+00:00"), "start_ist");
        reject(replace(csv, "2026-12-15", "2026-12-14"), "same day");
    } else if (name == "duplicates") {
        reject(csv + first, "line 14");
        reject(csv + replace(first, "610", "700"), "duplicate");
    } else if (name == "completeness") {
        reject(replace(csv, first, ""), "missing symbol ALPHA");
        reject(csv.substr(0, csv.rfind("2026-")), "missing symbol BETA");
        const auto start = csv.find("2026-12-15T09:16");
        reject(csv.substr(0, start) + csv.substr(csv.find("2026-12-15T09:17")), "missing minute");
    } else if (name == "configuration") {
        Options opt;
        opt.symbols = {"ALPHA", "BETA"};
        reject(header + first, "missing symbol BETA", opt);
        reject(replace(csv, "ALPHA", "OTHER"), "unexpected symbol", opt);
        opt.start = parse_minute("2026-12-15T09:15:00+05:30");
        opt.minutes = 5;
        reject(csv, "outside", opt);
        opt.minutes = 7;
        reject(csv, "missing minute", opt);
        opt.start = parse_minute("2026-12-15T09:14:00+05:30");
        reject(csv, "missing minute 2026-12-15T09:14", opt);
        opt.start = parse_minute("2026-12-15T23:59:00+05:30");
        reject(csv, "single-day", opt);
        opt = {};
        opt.symbols = {"ALPHA", "ALPHA"};
        reject(csv, "duplicate configured symbol", opt);
        opt = {};
        opt.buffer_budget = 1024;
        reject(csv, "line 4: input exceeds buffer budget", opt);
    } else if (name == "full_session") {
        Options opt;
        opt.start = parse_minute("2026-12-15T09:15:00+05:30");
        opt.minutes = 375;
        for (int i = 0; i < 500; ++i) opt.symbols.push_back("S" + std::to_string(1000 + i));
        std::ostringstream data;
        data << header;
        for (int i = opt.minutes - 1; i >= 0; --i) {
            const auto time = timestamp(*opt.start + std::chrono::minutes{i});
            for (const auto& symbol : opt.symbols)
                data << time << ',' << symbol << ",100,102,98,101,500\n";
        }
        const auto session = load(data.str(), opt);
        check(session.groups.size() == 375 && session.symbols == opt.symbols, "session size");
        std::size_t opens = 0, closes = 0;
        replay(session,
            [&](Minute, SymbolId, Paise) { ++opens; },
            [&](Minute, const Bar&) { ++closes; });
        check(opens == 187500 && closes == 187500, "full session event count");
        check(timestamp(session.groups.back().start) == "2026-12-15T15:29:00+05:30",
              "last bar of full session");
    } else if (name == "boundaries") {
        const auto midnight = replace(first, "2026-12-15T09:15", "2024-02-29T23:59");
        check(render(load(header + midnight)).find("2024-03-01T00:00:00+05:30,CLOSE") !=
              std::string::npos, "midnight rollover");
        reject(header + std::string(5000, 'a'), "line 2");
    } else {
        throw std::runtime_error("unknown test");
    }
}
} // namespace

int main(int argc, char** argv) {
    try {
        check(argc == 3, "expected fixture and case");
        std::ifstream input(argv[1]);
        check(input.good(), "cannot read fixture");
        std::ostringstream csv;
        csv << input.rdbuf();
        test(argv[2], csv.str());
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
