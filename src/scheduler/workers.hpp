#pragma once

#include "scheduler/execution.hpp"
#include "scheduler/graph.hpp"

#include <condition_variable>
#include <deque>
#include <exception>
#include <mutex>
#include <thread>

namespace paralleltrade {

// One coordinator submits one group at a time. A queue owns only waiting jobs.
// The separate remaining count includes running and not-yet-submitted jobs.
class Workers {
    struct Job {
        const Group* input;
        std::size_t group, first, stride;
        Task* trace;
        std::size_t last = 0; // exclusive, zero means full width
        std::size_t node = max_nodes; // sentinel for whole-symbol jobs
    };
    struct Queue {
        std::condition_variable ready;
        std::deque<Job> jobs;
    };
    const Session& session_;
    const Execution& options_;
    const std::vector<History>& history_;
    std::vector<Checks>& slots_;
    Measurements& metrics_;
    const Graph* graph_;
    std::vector<Features> features_;
    std::vector<std::size_t> pending_;
    std::mutex mutex_;
    std::condition_variable space_, finished_;
    std::vector<Queue> queues_;
    std::size_t queued_ = 0, remaining_ = 0;
    bool stopping_ = false;
    std::exception_ptr error_;
    std::size_t failed_group_ = 0, failed_symbol_ = 0, failed_node_ = 0;
    std::vector<std::thread> threads_;
    Clock::time_point origin_;

    std::int64_t estimate_ns_ = 0, work_ns_ = 0;
    std::size_t offset_ = 0;
    bool adaptive() const { return options_.mode == Mode::adaptive; }
    bool can_steal() const { return adaptive() && options_.stealing; }
    void worker(std::size_t id);
    Job take(std::size_t id, Queue& own);
    void execute(const Job& job, std::size_t worker, SymbolId& symbol);
    Job node_job(const Group&, std::size_t group, SymbolId id, std::size_t node,
                 std::int64_t ready);
    void enqueue(Job job, Queue& queue);
    void wait_for_space(std::unique_lock<std::mutex>& lock);
    void check_running() const;
    void join();
public:
    Workers(const Session&, const Execution&, const std::vector<History>&, std::vector<Checks>&, Measurements&);
    ~Workers();
    void cancel();
    void calibrate();
    void run(const Group& group, std::size_t index, Clock::time_point origin);
};
} // namespace paralleltrade
