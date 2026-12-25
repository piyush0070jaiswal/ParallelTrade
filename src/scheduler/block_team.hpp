#pragma once

#include <algorithm>
#include <atomic>
#include <condition_variable>
#include <exception>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <utility>
#include <vector>

namespace paralleltrade {

// One synchronous submission at a time per calling thread. Only workers that
// actually took work must rendezvous before the caller can release its buffers.
class BlockTeam {
    struct Job {
        std::function<void(std::size_t, std::size_t)> fn;
        std::size_t count, lanes;
        std::atomic<std::size_t> next{0};
        std::exception_ptr error{};
    };
    std::mutex mutex_;
    std::condition_variable ready_, done_;
    Job *job_ = nullptr;
    std::size_t active_ = 0;
    bool stopping_ = false;
    std::vector<std::thread> threads_;

    void take(Job &job, std::size_t id) {
        try {
            for (;;) {
                const auto block = job.next.fetch_add(1, std::memory_order_relaxed);
                if (block >= job.count)
                    return;
                job.fn(id, block);
            }
        } catch (...) {
            job.next.store(job.count, std::memory_order_relaxed);
            std::lock_guard lock(mutex_);
            if (!job.error)
                job.error = std::current_exception();
        }
    }

    void worker(std::size_t id) {
        std::unique_lock lock(mutex_);
        for (;;) {
            ready_.wait(lock, [&] {
                return stopping_ || (job_ && id < job_->lanes &&
                                     job_->next.load(std::memory_order_relaxed) < job_->count);
            });
            if (stopping_)
                return;
            auto *current = job_;
            ++active_;
            lock.unlock();
            take(*current, id);
            lock.lock();
            if (--active_ == 0)
                done_.notify_one();
        }
    }

    void shutdown() {
        {
            std::lock_guard lock(mutex_);
            stopping_ = true;
        }
        ready_.notify_all();
        for (auto &thread : threads_)
            thread.join();
    }

  public:
    explicit BlockTeam(std::size_t lanes) {
        threads_.reserve(lanes - 1);
        try {
            for (std::size_t id = 1; id < lanes; ++id)
                threads_.emplace_back(&BlockTeam::worker, this, id);
        } catch (...) {
            shutdown();
            throw;
        }
    }
    ~BlockTeam() { shutdown(); }
    std::size_t size() const { return threads_.size() + 1; }

    template <class F> void run(std::size_t lanes, std::size_t blocks, F &&fn) {
        Job job{std::forward<F>(fn), blocks, lanes};
        {
            std::lock_guard lock(mutex_);
            job_ = &job;
        }
        ready_.notify_all();
        take(job, 0);
        std::unique_lock lock(mutex_);
        job_ = nullptr;
        done_.wait(lock, [&] { return active_ == 0; });
        if (job.error)
            std::rethrow_exception(job.error);
    }
};

// Reuse a bounded set of parked helpers across replays. Explicit large
// teams use scoped threads so a rare large request cannot retain them.
template <class F> void run_blocks(std::size_t lanes, std::size_t blocks, F &&fn) {
    lanes = std::min(lanes, blocks);
    if (lanes <= 1) {
        for (std::size_t b = 0; b < blocks; ++b)
            fn(0, b);
    } else if (lanes > 8) {
        BlockTeam(lanes).run(lanes, blocks, std::forward<F>(fn));
    } else {
        thread_local std::unique_ptr<BlockTeam> team;
        if (!team || team->size() < lanes)
            team = std::make_unique<BlockTeam>(lanes);
        // A callback may itself run a replay. Keep the busy team out of
        // the cache until the job returns, including exceptional exits.
        auto busy = std::move(team);
        busy->run(lanes, blocks, std::forward<F>(fn));
        team = std::move(busy);
    }
}
} // namespace paralleltrade
