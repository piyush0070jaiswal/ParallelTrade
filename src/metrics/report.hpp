#pragma once

#include "scheduler/execution.hpp"
#include <iosfwd>

namespace paralleltrade {
double process_seconds();
std::uint64_t peak_rss_bytes();
void write_metrics(std::ostream&, const Session&, const Measurements&);
void write_trace(std::ostream&, const Session&, const Measurements&, std::string_view run_id);
void write_workers(std::ostream&, const Measurements&);
void write_graph(std::ostream&);
} // namespace paralleltrade
