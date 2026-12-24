#include "metrics/report.hpp"
#include "scheduler/graph.hpp"

#include <algorithm>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <thread>
#if defined(__unix__) || defined(__APPLE__)
#include <sys/resource.h>
#endif
#ifdef __linux__
#include <unistd.h>
#include <sched.h>
#endif

namespace paralleltrade {
std::int64_t thread_ns() {
#ifdef CLOCK_THREAD_CPUTIME_ID
    timespec t{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t) == 0)
        return t.tv_sec * 1000000000LL + t.tv_nsec;
#endif
    return -1;
}

double process_seconds() {
#ifdef CLOCK_PROCESS_CPUTIME_ID
    timespec t{};
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t) == 0)
        return t.tv_sec + t.tv_nsec / 1e9;
#endif
    return static_cast<double>(std::clock()) / CLOCKS_PER_SEC;
}

std::uint64_t peak_rss_bytes() {
#ifdef __linux__
    // Linux getrusage can retain a high-water mark from the launcher across
    // exec. VmHWM belongs to this executable's address space.
    std::ifstream status("/proc/self/status");
    std::string line;
    while (std::getline(status, line)) {
        if (line.starts_with("VmHWM:")) return std::stoull(line.substr(6)) * 1024ULL;
    }
#endif
#if defined(__unix__) || defined(__APPLE__)
    rusage usage{};
    if (getrusage(RUSAGE_SELF, &usage) == 0) {
#ifdef __APPLE__
        return usage.ru_maxrss;
#else
        return usage.ru_maxrss * 1024ULL;
#endif
    }
#endif
    return 0;
}

namespace {
double cores() {
    double count = std::thread::hardware_concurrency();
#ifdef __linux__
    cpu_set_t set;
    if (sched_getaffinity(0, sizeof(set), &set) == 0) count = CPU_COUNT(&set);
    double quota, period;
    if (std::ifstream("/sys/fs/cgroup/cpu.max") >> quota >> period && period > 0)
        count = std::min(count, quota / period);
#endif
    return count;
}

std::uint64_t ram_bytes() {
#ifdef __linux__
    const auto pages = sysconf(_SC_PHYS_PAGES);
    const auto size = sysconf(_SC_PAGESIZE);
    if (pages <= 0 || size <= 0) return 0;
    const auto physical = std::uint64_t(pages) * size;
    std::uint64_t limit;
    if (std::ifstream("/sys/fs/cgroup/memory.max") >> limit) return std::min(physical, limit);
    return physical;
#else
    return 0;
#endif
}

// Stable non-cryptographic fingerprint of the validated replay, independent of CSV row order.
std::uint64_t fingerprint(const Session& session) {
    std::uint64_t h = 14695981039346656037ULL;
    auto byte = [&](unsigned char c) { h = (h ^ c) * 1099511628211ULL; };
    auto word = [&](std::uint64_t value) {
        for (int i=0; i<8; ++i) { byte(value & 255); value >>= 8; }
    };
    for (const auto& symbol : session.symbols) {
        for (auto ch : symbol) byte(ch);
        byte(0);
    }
    for (const auto& group : session.groups) {
        word(group.start.time_since_epoch().count());
        for (const auto& b : group.bars) {
            word(b.open); word(b.high); word(b.low); word(b.close); word(b.volume);
        }
    }
    return h;
}
} // namespace

void write_metrics(std::ostream& out, const Session& session, const Measurements& m) {
    auto samples = m.latency_ns;
    std::ranges::sort(samples);
    const auto percentile = [&](std::size_t p) {
        return samples.at((samples.size()*p+99)/100 - 1) / 1000.0;
    };
    const auto seconds = m.elapsed_ns / 1e9;
    const auto cpu = cores();
    const auto ram = ram_bytes();
    out << "mode,workers,queue_capacity,trace,input_fnv64,samples,elapsed_ns,p50_us,p95_us,p99_us,"
           "bars_per_second,cpu_seconds,cpu_cores,cpu_pct,peak_rss_bytes,memory_limit_bytes,"
           "memory_pct,peak_queue,producer_waits,producer_wait_ns,"
           "dispatch_ns,stealing,controlled,local_groups,batch_groups,split_groups,steal_attempts,steals\n"
        << std::setprecision(12) << mode_name(m.mode) << ',' << m.workers << ',' << m.capacity << ','
        << !m.tasks.empty() << ',' << std::hex << fingerprint(session) << std::dec << ','
        << samples.size() << ',' << m.elapsed_ns << ',' << percentile(50) << ',' << percentile(95)
        << ',' << percentile(99) << ',';
    if (seconds > 0) out << samples.size()/seconds;
    out << ',' << m.cpu_seconds << ',' << cpu << ',';
    if (cpu > 0 && seconds > 0) out << 100*m.cpu_seconds/(cpu*seconds);
    out << ',';
    if (m.peak_rss_bytes) out << m.peak_rss_bytes;
    out << ',';
    if (ram) out << ram;
    out << ',';
    if (ram && m.peak_rss_bytes) out << 100.0*m.peak_rss_bytes/ram;
    out << ',' << m.peak_queue << ',' << m.waits << ',' << m.producer_wait_ns
        << ',' << m.dispatch_ns << ',' << m.stealing << ',' << m.controlled;
    for (auto kind : {"local", "batch", "split"})
        out << ',' << std::ranges::count(m.policy, kind, &Policy::choice);
    std::size_t probes = 0, transfers = 0;
    for (const auto& p : m.policy) {
        probes += p.attempts;
        transfers += p.stolen;
    }
    out << ',' << probes << ',' << transfers << '\n';
}

namespace {
template<class T>
void list(std::ostream& out, const std::vector<T>& items) {
    for (std::size_t i = 0; i < items.size(); ++i) {
        if (i) out << '|';
        out << items[i];
    }
}
} // namespace

void write_graph(std::ostream& out) {
    const auto& graph = breakout_graph();
    out << "node_id,name,inputs,output,parent_nodes\n";
    for (std::size_t id = 0; id < graph.nodes.size(); ++id) {
        const auto& node = graph.nodes[id];
        out << id << ',' << node.name << ',';
        list(out, node.inputs);
        out << ',' << node.output << ',';
        list(out, graph.parents[id]);
        out << '\n';
    }
}

void write_trace(std::ostream& out, const Session& session, const Measurements& m,
                 std::string_view run_id) {
    const bool adaptive = m.mode == Mode::adaptive;
    const auto* graph = (m.mode == Mode::dag || adaptive) ? &breakout_graph() : nullptr;
    out << "group,first_symbol,symbol_index,stride,count,worker,depth,enqueue_ns,start_ns,end_ns,"
           "wait_ns,run_id,task_id,first_decision_id,node_id,node,prerequisites,ready_ns,"
           "dispatch,cpu_ns,output_value,owner,stolen,stolen_ns\n";
    for (std::size_t i = 0; i < m.tasks.size(); ++i) {
        const auto& t = m.tasks[i];
        const auto width = session.symbols.size();
        const auto count = t.span ? t.span : 1 + (width - 1 - t.first) / t.stride;
        const auto decision = t.group * width + t.first;
        const bool queued = m.mode != Mode::serial && !t.local;
        if (t.worker >= m.workers + (adaptive && t.local) || t.group >= session.groups.size() || t.depth > m.capacity ||
            t.start_ns < t.ready_ns || t.end_ns < t.start_ns || t.end_ns > m.elapsed_ns ||
            (queued && (t.enqueue_ns < t.ready_ns || t.start_ns < t.enqueue_ns)))
            throw std::logic_error("invalid trace timing or worker");
        out << t.group << ',' << session.symbols.at(t.first) << ',' << t.first << ','
            << t.stride << ',' << count << ',' << t.worker << ',' << t.depth << ',';
        if (queued) out << t.enqueue_ns;
        out << ',' << t.start_ns << ',' << t.end_ns << ',';
        if (queued) out << t.start_ns - t.enqueue_ns;
        out << ',' << run_id << ',' << i+1 << ',' << decision+1 << ',';
        const bool split = graph && (!adaptive || m.policy.at(t.group).choice == "split");
        if (split) {
            const auto base = adaptive ? m.policy[t.group].offset + t.first * graph->nodes.size()
                                       : decision * graph->nodes.size();
            if (t.node >= graph->nodes.size() || base + t.node != i)
                throw std::logic_error("invalid DAG task key");
            out << t.node << ',' << graph->nodes[t.node].name << ',';
            const auto& parents = graph->parents[t.node];
            for (std::size_t j = 0; j < parents.size(); ++j) {
                const auto parent = base + parents[j];
                if (m.tasks[parent].end_ns > t.ready_ns)
                    throw std::logic_error("DAG node ready before predecessor completion");
                if (j) out << '|';
                out << parent+1;
            }
            out << ',' << t.ready_ns;
        } else {
            out << ",evaluate,," << (queued ? t.enqueue_ns : t.start_ns);
        }
        out << ',' << (queued ? "queued" : "local") << ',';
        if (t.cpu_ns >= 0) out << t.cpu_ns;
        out << ',';
        if (split && t.value >= 0) out << t.value;
        out << ',';
        if (queued && adaptive) out << t.owner;
        out << ',' << t.stolen << ',';
        if (t.stolen) out << t.stolen_ns;
        out << '\n';
    }
}

void write_workers(std::ostream& out, const Measurements& m) {
    struct Totals {
        std::size_t jobs = 0, local = 0;
        std::int64_t wall = 0, cpu = 0;
    };
    std::vector<Totals> totals(m.workers + (m.mode == Mode::adaptive));
    for (const auto& t : m.tasks) {
        auto& worker = totals.at(t.worker);
        ++worker.jobs;
        worker.local += (m.mode == Mode::serial || t.local);
        worker.wall += t.end_ns - t.start_ns;
        if (worker.cpu >= 0) worker.cpu = t.cpu_ns < 0 ? -1 : worker.cpu + t.cpu_ns;
    }
    out << "worker,tasks,local_tasks,task_wall_ns,task_cpu_ns\n";
    for (std::size_t id = 0; id < totals.size(); ++id) {
        const auto& w = totals[id];
        out << id << ',' << w.jobs << ',' << w.local << ',' << w.wall << ',';
        if (w.cpu >= 0) out << w.cpu;
        out << '\n';
    }
}
} // namespace paralleltrade
