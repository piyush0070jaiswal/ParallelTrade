#include "replay/session.hpp"

#include <ostream>

namespace paralleltrade {
void write_events(const Session& session, std::ostream& output) {
    output << "time_ist,event,symbol,open_p,high_p,low_p,close_p,volume\n";
    replay(session,
        [&](Minute time, SymbolId id, Paise price) {
            output << timestamp(time) << ",OPEN," << session.symbols[id] << ','
                   << price << ",,,,\n";
        },
        [&](Minute time, const Bar& bar) {
            output << timestamp(time) << ",CLOSE," << session.symbols[bar.symbol] << ','
                   << bar.open << ',' << bar.high << ',' << bar.low << ','
                   << bar.close << ',' << bar.volume << '\n';
        });
}
} // namespace paralleltrade
