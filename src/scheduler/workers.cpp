#include "scheduler/workers.hpp"
#include "scheduler/adaptive.hpp"
#include "strategy/robust.hpp"

#include <stdexcept>

namespace paralleltrade {
Workers::Workers(const Session& session, const Execution& options, const std::vector<History>& history,
                 std::vector<Checks>& slots, Measurements& metrics)
    : session_(session), options_(options), history_(history), slots_(slots), metrics_(metrics),
      graph_((options.mode == Mode::dag || options.mode == Mode::adaptive) ? &breakout_graph() : nullptr),
      features_(graph_ ? slots.size() : 0),
      pending_(graph_ ? slots.size() * graph_->nodes.size() : 0),
      queues_((options.mode == Mode::partition || options.mode == Mode::adaptive) ? options.workers : 1) {
    if (options.mode == Mode::serial || options.mode == Mode::precompute) return;
    threads_.reserve(options.workers);
    try {
        for (std::size_t id = 0; id < options.workers; ++id)
            threads_.emplace_back(&Workers::worker, this, id);
    } catch (...) {
        join();
        throw;
    }
}

Workers::~Workers() { join(); }

void Workers::join() {
    cancel();
    for (auto& thread : threads_) thread.join();
}

void Workers::cancel() {
    {
        std::lock_guard lock(mutex_);
        stopping_ = true;
    }
    for (auto& queue : queues_) queue.ready.notify_all();
    space_.notify_all();
    finished_.notify_all();
}

// Called by the coordinator with the mutex held.
void Workers::check_running() const {
    if (error_) {
        const auto prefix = "worker failed at group " + std::to_string(failed_group_) +
                            ", symbol " + std::to_string(failed_symbol_) +
                            (graph_ && failed_node_ != max_nodes ? ", node " + graph_->nodes[failed_node_].name : "") + ": ";
        try { std::rethrow_exception(error_); }
        catch (const std::exception& e) { throw std::runtime_error(prefix + e.what()); }
        catch (...) { throw std::runtime_error(prefix + "unknown exception"); }
    }
    if (stopping_ || options_.stop.stop_requested()) throw std::runtime_error("cancelled");
}

Workers::Job Workers::node_job(const Group& input, std::size_t group, SymbolId id,
                               std::size_t node, std::int64_t ready) {
    Task* trace = nullptr;
    if (options_.trace) {
        trace = &metrics_.tasks[offset_ + id * graph_->nodes.size() + node];
        *trace = {group, id, slots_.size(), 0, queued_, 0, 0, 0};
        trace->node = node;
        trace->ready_ns = ready;
    }
    return {&input, group, id, slots_.size(), trace, 0, node};
}

// The coordinator may wait. Workers only call enqueue when a slot is free.
void Workers::wait_for_space(std::unique_lock<std::mutex>& lock) {
    if (queued_ == options_.capacity) {
        ++metrics_.waits;
        const auto start = Clock::now();
        space_.wait(lock, [&]{ return stopping_ || queued_ < options_.capacity; });
        metrics_.producer_wait_ns += ns_since(start);
    }
    check_running();
}

void Workers::enqueue(Job job, Queue& queue) {
    if (job.trace) {
        job.trace->owner = &queue - queues_.data();
        job.trace->depth = queued_ + 1;
        job.trace->enqueue_ns = ns_since(origin_);
    }
    queue.jobs.push_back(job);
    metrics_.peak_queue = std::max(metrics_.peak_queue, ++queued_);
    if (adaptive() && job.input)
        metrics_.policy.back().peak = std::max(metrics_.policy.back().peak, queued_);
    (can_steal() ? queues_.front() : queue).ready.notify_one();
}

void Workers::execute(const Job& job, std::size_t worker, SymbolId& symbol) {
    auto* trace = job.trace;
    if (trace) {
        trace->worker = worker;
        trace->start_ns = ns_since(origin_);
    }
    const auto cpu = trace ? thread_ns() : -1;
    if (job.node != max_nodes) {
        const auto& node = graph_->nodes[job.node];
        const bool final = graph_->children[job.node].empty();
        if (options_.node_hook) options_.node_hook(job.group, symbol, job.node);
        if (final && options_.hook) options_.hook(job.group, symbol, false);
        if (final && options_.stress_rounds)
            cpu_load(job.input->bars[symbol].close, options_.stress_rounds);
        auto value = node.compute(job.input->bars[symbol], history_[symbol],
                                        features_[symbol], slots_[symbol]);
        if (final && options_.robust) {
            slots_[symbol].confirmed = robust_breakout(session_, job.group, job.input->bars[symbol]);
            value = slots_[symbol].hold_reason().empty();
        }
        if (trace) {
            trace->value = value;
            trace->end_ns = ns_since(origin_);
        }
        if (final && options_.hook) options_.hook(job.group, symbol, true);
    } else {
        const auto end = job.last ? job.last : slots_.size();
        for (; symbol < end; symbol += job.stride) {
            if (options_.stop.stop_requested()) return;
            if (options_.hook) options_.hook(job.group, symbol, false);
            if (options_.stress_rounds)
                cpu_load(job.input->bars[symbol].close, options_.stress_rounds);
            slots_[symbol] = evaluate(job.input->bars[symbol], history_[symbol]);
            if (options_.robust)
                slots_[symbol].confirmed = robust_breakout(session_, job.group, job.input->bars[symbol]);
            if (trace) trace->end_ns = ns_since(origin_);
            if (options_.hook) options_.hook(job.group, symbol, true);
        }
    }
    if (cpu >= 0) trace->cpu_ns = thread_ns() - cpu;
}

// Calibration jobs have no input and never mutate histories, counters or traces.
void Workers::calibrate() {
    std::array<std::int64_t, 15> samples{};
    std::unique_lock lock(mutex_);
    for (std::size_t i = 0; i < samples.size(); ++i) {
        check_running();
        remaining_ = 1;
        const auto start = Clock::now();
        queues_[i % queues_.size()].jobs.push_back({nullptr,0,0,0,nullptr});
        ++queued_;
        queues_[can_steal() ? 0 : i % queues_.size()].ready.notify_one();
        finished_.wait(lock, [&]{ return stopping_ || !remaining_; });
        check_running();
        samples[i] = ns_since(start);
    }
    std::ranges::sort(samples);
    metrics_.dispatch_ns = std::max<std::int64_t>(1, samples[samples.size()/2]);
}

// Called with mutex_ held. Owners take the front, thieves take the back.
// The common wakeup predicate is true only if at least one queue has a job.
Workers::Job Workers::take(std::size_t id, Queue& own) {
    if (!own.jobs.empty()) {
        auto job = own.jobs.front();
        own.jobs.pop_front();
        return job;
    }
    std::size_t probes = 0;
    for (std::size_t step = 1; step < queues_.size(); ++step) {
        auto& other = queues_[(id + step) % queues_.size()].jobs;
        ++probes;
        if (other.empty()) continue;
        auto job = other.back();
        other.pop_back();
        if (job.input) {
            metrics_.policy.back().attempts += probes;
            ++metrics_.policy.back().stolen;
            if (job.trace) {
                job.trace->stolen = true;
                job.trace->stolen_ns = ns_since(origin_);
            }
        }
        return job;
    }
    throw std::logic_error("no queued job after wakeup");
}

void Workers::worker(std::size_t id) {
    auto& queue = queues_[(options_.mode == Mode::partition || adaptive()) ? id : 0];
    // Local work descends from a single symbol, so one graph bounds the stack.
    std::array<Job, max_nodes> local;
    std::size_t local_count = 0;
    for (;;) {
        std::unique_lock lock(mutex_);
        Job job;
        if (local_count) {
            if (stopping_) return;
            job = local[--local_count];
            lock.unlock();
        } else {
            auto& signal = can_steal() ? queues_.front().ready : queue.ready;
            signal.wait(lock, [&]{ return stopping_ || (can_steal() ? queued_ != 0 : !queue.jobs.empty()); });
            if (stopping_) return;
            job = take(id, queue);
            --queued_;
            if (!job.input) {
                --remaining_;
                finished_.notify_one();
                continue;
            }
            lock.unlock();
            space_.notify_one();
        }

        auto symbol = job.first;
        try {
            const auto start = adaptive() ? Clock::now() : Clock::time_point{};
            execute(job, id, symbol);
            const auto duration = adaptive() ? ns_since(start) : 0;
            lock.lock();
            work_ns_ += duration;
            if (stopping_ || options_.stop.stop_requested()) return;
            // All producers publish through this lock. Only the last producer
            // can take a child's counter to zero and schedule it exactly once.
            if (job.node != max_nodes) {
                for (auto child : graph_->children[job.node]) {
                    auto& waiting = pending_[symbol * graph_->nodes.size() + child];
                    if (waiting == 0) throw std::logic_error("duplicate dependency");
                    if (--waiting) continue;
                    auto next = node_job(*job.input, job.group, symbol, child,
                                         options_.trace ? ns_since(origin_) : 0);
                    if (queued_ == options_.capacity) {
                        if (next.trace) next.trace->local = true;
                        local.at(local_count++) = next;
                    } else {
                        enqueue(next, queue);
                    }
                }
            }
            if (--remaining_ == 0) finished_.notify_one();
        } catch (...) {
            if (!lock.owns_lock()) lock.lock();
            if (!error_) {
                error_ = std::current_exception();
                failed_group_ = job.group;
                failed_symbol_ = symbol;
                failed_node_ = job.node;
            }
            stopping_ = true;
            lock.unlock();
            cancel();
            return;
        }
    }
}

void Workers::run(const Group& group, std::size_t index, Clock::time_point origin) {
    const auto symbols = slots_.size();
    std::unique_lock lock(mutex_);
    check_running();
    origin_ = origin;
    work_ns_ = 0;
    offset_ = graph_ ? index * symbols * graph_->nodes.size() : 0;
    if (adaptive()) {
        auto plan = choose_policy(options_, symbols, estimate_ns_, metrics_.dispatch_ns);
        if (plan.choice == "split") plan.jobs = symbols * graph_->nodes.size();
        plan.offset = offset_ = metrics_.tasks.size();
        metrics_.policy.push_back(plan);
        if (options_.trace) metrics_.tasks.resize(offset_ + plan.jobs);
    }
    if (adaptive() && metrics_.policy.back().choice == "local") {
        Task* trace = options_.trace ? &metrics_.tasks[offset_] : nullptr;
        if (trace) {
            *trace = {index, 0, 1, options_.workers, 0, 0, 0, 0};
            trace->local = true;
        }
        Job job{&group, index, 0, 1, trace};
        SymbolId first = 0;
        lock.unlock();
        const auto start = Clock::now();
        execute(job, options_.workers, first);
        const auto duration = ns_since(start);
        lock.lock();
        work_ns_ = duration;
    } else if (graph_ && (!adaptive() || metrics_.policy.back().choice == "split")) {
        const auto nodes = graph_->nodes.size();
        remaining_ = symbols * nodes;
        const auto ready = options_.trace ? ns_since(origin) : 0;
        for (SymbolId id = 0; id < symbols; ++id) {
            features_[id] = {};
            for (std::size_t node = 0; node < nodes; ++node)
                pending_[id*nodes+node] = graph_->parents[node].size();
            for (auto root : graph_->roots) {
                wait_for_space(lock);
                const auto owner = adaptive() ? (id + root) % options_.workers : 0;
                enqueue(node_job(group, index, id, root, ready), queues_[owner]);
            }
        }
    } else {
        const bool partition = options_.mode == Mode::partition;
        const auto count = adaptive() ? metrics_.policy.back().jobs :
                           partition ? std::min(symbols, options_.workers) : symbols;
        remaining_ = count;
        for (std::size_t i = 0; i < count; ++i) {
            wait_for_space(lock);
            const auto first = symbols * i / count;
            const auto last = symbols * (i+1) / count;
            Task* trace = options_.trace ? &metrics_.tasks[(adaptive() ? offset_ : index * count) + i] : nullptr;
            if (trace) {
                *trace = {index, first, 1, 0, 0, 0, 0, 0};
                trace->span = last - first;
            }
            enqueue({&group, index, first, 1, trace, last}, queues_[adaptive() ? i % options_.workers : partition ? i : 0]);
        }
    }
    finished_.wait(lock, [&]{ return stopping_ || !remaining_; });
    check_running();
    if (adaptive()) {
        const auto sample = std::max<std::int64_t>(1, work_ns_ / std::int64_t(symbols));
        metrics_.policy.back().observed_ns = sample;
        estimate_ns_ = estimate_ns_ ? (3*estimate_ns_ + sample)/4 : sample;
    }
}
} // namespace paralleltrade
