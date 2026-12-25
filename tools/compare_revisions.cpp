// Paired revision check. Link with a renamed copy of the v1.0 precompute routine
// and simulation entry point, sharing the same accounting and session libraries.
#include "replay/session.hpp"
#include "simulation/serial.hpp"
#include <array>
#include <fstream>
#include <iostream>
#include <stdexcept>

namespace paralleltrade {
Result previous_simulate(const Session &, Paise, const Execution &);
}
using namespace paralleltrade;
int main(int argc, char **argv) {
    if (argc != 2)
        return 2;
    std::ifstream in(argv[1]);
    const auto session = load_session(in);
    const auto ref = simulate(session);
    const std::array<std::array<int, 3>, 6> orders{
        {{0, 1, 2}, {1, 2, 0}, {2, 0, 1}, {0, 2, 1}, {2, 1, 0}, {1, 0, 2}}};
    Execution parallel;
    parallel.mode = Mode::precompute;
    parallel.workers = 2;
    std::cout << "trial,serial_ns,previous_ns,current_ns\n";
    for (int i = -1; i < 1200; ++i) {
        std::array<std::int64_t, 3> times{};
        for (auto mode : orders[(i + 6) % 6]) {
            const auto begin = Clock::now();
            const auto result = mode == 1   ? previous_simulate(session, default_cash, parallel)
                                : mode == 2 ? simulate(session, default_cash, parallel)
                                            : simulate(session);
            times[mode] = ns_since(begin);
            if (result.initial_cash != ref.initial_cash || result.ledger != ref.ledger ||
                result.portfolio != ref.portfolio || result.decisions != ref.decisions)
                throw std::runtime_error("serial mismatch");
        }
        if (i >= 0)
            std::cout << i << ',' << times[0] << ',' << times[1] << ',' << times[2] << '\n';
    }
}
