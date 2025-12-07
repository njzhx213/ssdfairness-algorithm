#pragma once

#include "scheduler.hpp"
#include "wear_monitor.hpp"

#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdlib>
#include <deque>
#include <iostream>
#include <limits>
#include <memory>
#include <optional>
#include <unordered_map>
#include <vector>

namespace ssd {

namespace detail {
inline bool sched_debug_enabled() {
    static bool enabled = std::getenv("SCHED_DEBUG") != nullptr;
    return enabled;
}

template <typename... Args>
void sched_debug(Args&&... args) {
    if (!sched_debug_enabled()) return;
    (std::cerr << ... << args) << '\n';
}
} // namespace detail

// RoundRobinScheduler cycles through users in order, skipping empty queues.
class RoundRobinScheduler : public Scheduler {
    std::vector<std::deque<Request>> queues_;
    int next_ = 0;

public:
    void set_users(int n) override {
        queues_.assign(std::max(n, 0), {});
        next_ = 0;
    }

    void enqueue(const Request& r) override {
        if (r.user_id < 0 || r.user_id >= static_cast<int>(queues_.size()))
            return;
        queues_[r.user_id].push_back(r);
        detail::sched_debug("[rr enqueue] uid=", r.user_id, " sz=", r.size_bytes);
    }

    // pick_user returns the next user id that has pending work.
    std::optional<int> pick_user(double) override {
        if (queues_.empty()) return std::nullopt;

        for (int i = 0; i < static_cast<int>(queues_.size()); ++i) {
            int candidate = (next_ + i) % queues_.size();
            if (!queues_[candidate].empty()) {
                next_ = (candidate + 1) % queues_.size();
                detail::sched_debug("[rr pick] uid=", candidate, " next=", next_);
                return candidate;
            }
        }
        return std::nullopt;
    }

    std::optional<Request> pop(int uid) override {
        if (uid < 0 || uid >= static_cast<int>(queues_.size()) || queues_[uid].empty())
            return std::nullopt;
        Request r = queues_[uid].front();
        queues_[uid].pop_front();
        detail::sched_debug("[rr pop] uid=", uid, " sz=", r.size_bytes, " remaining=", queues_[uid].size());
        return r;
    }

    bool empty() const override {
        for (const auto& q : queues_)
            if (!q.empty()) return false;
        return true;
    }
};

// DeficitRoundRobinScheduler enforces byte-level fairness using deficit counters.
class DeficitRoundRobinScheduler : public Scheduler {
    std::vector<std::deque<Request>> queues_;
    std::vector<int64_t> deficit_;
    std::vector<double> weights_;
    // Default quantum: 16KB is a good balance for typical SSD workloads (4KB-64KB range)
    // For optimal results, use sqrt(min_request_size * max_request_size)
    double quantum_ = 16384.0;
    int next_ = 0;

public:
    void set_users(int n) override {
        queues_.assign(std::max(n, 0), {});
        deficit_.assign(queues_.size(), 0);
        weights_.assign(queues_.size(), 1.0);
        next_ = 0;
    }

    void set_quantum(double q) override {
        if (q > 0.0) quantum_ = q;
    }

    void set_weights(const std::vector<double>& w) override {
        if (queues_.empty()) return;
        weights_.assign(queues_.size(), 1.0);
        for (size_t i = 0; i < weights_.size() && i < w.size(); ++i)
            weights_[i] = std::max(w[i], 0.0);
    }

    void enqueue(const Request& r) override {
        if (r.user_id < 0 || r.user_id >= static_cast<int>(queues_.size()))
            return;
        queues_[r.user_id].push_back(r);
        detail::sched_debug("[drr enqueue] uid=", r.user_id, " sz=", r.size_bytes);
    }

    // pick_user adds quantum credit and selects the first user whose request fits.
    // FIX: Loop until at least one user can send to avoid deadlock when quantum < request_size
    std::optional<int> pick_user(double) override {
        if (queues_.empty()) return std::nullopt;

        // Check if there are any pending requests
        bool has_pending = false;
        for (const auto& q : queues_) {
            if (!q.empty()) { has_pending = true; break; }
        }
        if (!has_pending) return std::nullopt;

        // Keep accumulating deficit until someone can send
        // Max iterations = max_request_size / quantum (safety limit to prevent infinite loop)
        constexpr int kMaxRounds = 1000;
        for (int round = 0; round < kMaxRounds; ++round) {
        for (int i = 0; i < static_cast<int>(queues_.size()); ++i) {
            int uid = (next_ + i) % queues_.size();
            if (queues_[uid].empty()) continue;

            int64_t quantum = static_cast<int64_t>(quantum_ * weights_[uid]);
            if (quantum <= 0) quantum = static_cast<int64_t>(quantum_);
            deficit_[uid] += quantum;

            const Request& r = queues_[uid].front();
            if (deficit_[uid] >= static_cast<int64_t>(r.size_bytes)) {
                next_ = (uid + 1) % queues_.size();
                detail::sched_debug("[drr pick] uid=", uid, " deficit=", deficit_[uid],
                                        " need=", r.size_bytes, " next=", next_, " rounds=", round + 1);
                return uid;
                }
            }
        }
        // Should never reach here unless quantum is 0 or something is very wrong
        return std::nullopt;
    }

    std::optional<Request> pop(int uid) override {
        if (uid < 0 || uid >= static_cast<int>(queues_.size()) || queues_[uid].empty())
            return std::nullopt;

        Request r = queues_[uid].front();
        queues_[uid].pop_front();
        deficit_[uid] = std::max<int64_t>(0, deficit_[uid] - static_cast<int64_t>(r.size_bytes));
        assert(deficit_[uid] >= 0);
        detail::sched_debug("[drr pop] uid=", uid, " sz=", r.size_bytes,
                            " new_deficit=", deficit_[uid], " remaining=", queues_[uid].size());
        return r;
    }

    bool empty() const override {
        for (const auto& q : queues_) if (!q.empty()) return false;
        return true;
    }
};

// WeightedFairScheduler approximates WFQ by tagging requests with finish times.
class WeightedFairScheduler : public Scheduler {
    struct TaggedRequest {
        Request req;
        double finish_tag = 0.0;
    };

    std::vector<std::deque<TaggedRequest>> queues_;
    std::vector<double> weights_;
    std::vector<double> last_finish_;
    double virtual_time_ = 0.0;
    int active_flows_ = 0;

    void validate_active() const {
        if (!detail::sched_debug_enabled()) return;
        int observed = 0;
        for (const auto& q : queues_)
            if (!q.empty()) ++observed;
        assert(observed == active_flows_);
    }

public:
    void set_users(int n) override {
        queues_.assign(std::max(n, 0), {});
        weights_.assign(queues_.size(), 1.0);
        last_finish_.assign(queues_.size(), 0.0);
        active_flows_ = 0;
    }

    void set_weights(const std::vector<double>& w) override {
        if (queues_.empty()) return;
        for (size_t i = 0; i < queues_.size(); ++i) {
            if (i < w.size())
                weights_[i] = std::max(w[i], 1e-9);
            else
                weights_[i] = 1.0;
        }
    }

    void enqueue(const Request& r) override {
        if (r.user_id < 0 || r.user_id >= static_cast<int>(queues_.size()))
            return;

        double weight = weights_[r.user_id];
        double start_tag = std::max(last_finish_[r.user_id], virtual_time_);
        double finish_tag = start_tag + static_cast<double>(r.size_bytes) / weight;
        last_finish_[r.user_id] = finish_tag;

        bool was_empty = queues_[r.user_id].empty();
        queues_[r.user_id].push_back(TaggedRequest{r, finish_tag});
        if (was_empty) ++active_flows_;
        detail::sched_debug("[wfq enqueue] uid=", r.user_id, " sz=", r.size_bytes,
                            " finish_tag=", finish_tag);
        validate_active();
    }

    std::optional<int> pick_user(double now) override {
        if (queues_.empty() || active_flows_ == 0) return std::nullopt;
        virtual_time_ = std::max(virtual_time_, now);

        int best_uid = -1;
        double best_finish = std::numeric_limits<double>::infinity();
        for (int uid = 0; uid < static_cast<int>(queues_.size()); ++uid) {
            if (queues_[uid].empty()) continue;
            double finish = queues_[uid].front().finish_tag;
            if (finish < best_finish) {
                best_finish = finish;
                best_uid = uid;
            }
        }
        if (best_uid < 0) return std::nullopt;
        detail::sched_debug("[wfq pick] uid=", best_uid, " finish_tag=",
                            queues_[best_uid].front().finish_tag, " vt=", virtual_time_);
        return best_uid;
    }

    std::optional<Request> pop(int uid) override {
        if (uid < 0 || uid >= static_cast<int>(queues_.size()) || queues_[uid].empty())
            return std::nullopt;
        TaggedRequest tagged = queues_[uid].front();
        queues_[uid].pop_front();
        if (queues_[uid].empty()) --active_flows_;
        detail::sched_debug("[wfq pop] uid=", uid, " sz=", tagged.req.size_bytes,
                            " finish_tag=", tagged.finish_tag, " remaining=", queues_[uid].size());
        validate_active();
        return tagged.req;
    }

    bool empty() const override {
        for (const auto& q : queues_)
            if (!q.empty()) return false;
        return true;
    }
};

// FlinScheduler: Fairness-aware Latency Interference Normalizer
// Based on ISCA 2018 paper: "FLIN: Enabling Fairness and Enhancing Performance in Modern NVMe SSDs"
// 
// Key insight: Fairness = min(slowdown) / max(slowdown)
// Goal: equalize slowdowns across all flows by prioritizing disadvantaged flows
//
// Simplified implementation focusing on the CORE idea:
// - Track estimated slowdown per flow (RT_shared / RT_alone)
// - Prioritize flows with HIGHER slowdowns to equalize them
class FlinScheduler : public Scheduler {
    struct FlowStats {
        std::deque<Request> queue;
        
        // Slowdown tracking
        double estimated_alone_rt = 0.0001;   // Baseline RT (100us default)
        double estimated_slowdown = 1.0;      // Current slowdown estimate
        uint64_t completed_requests = 0;
        
        // For fair round-robin when slowdowns are similar
        int64_t virtual_time = 0;
    };

    std::vector<FlowStats> flows_;
    std::vector<double> priorities_;
    int next_user_ = 0;  // For round-robin fallback
    
    // Parameters
    double slowdown_alpha_ = 0.05;            // EWMA factor for slowdown updates (slower = more stable)
    double fairness_threshold_ = 0.3;         // When slowdown diff < 30%, use round-robin (more stable)

    double priority_for(int uid) const {
        if (uid >= 0 && uid < static_cast<int>(priorities_.size()) && priorities_[uid] > 0.0)
            return priorities_[uid];
        return 1.0;
    }

    // Estimate "alone" response time based on request characteristics
    double estimate_alone_rt(const Request& req) const {
        // Simple model based on SSD characteristics
        // Read: ~25us base + transfer time at 150MB/s per channel
        // Write: ~50us base + transfer time at 100MB/s per channel
        double base = (req.op == OpType::READ) ? 0.000025 : 0.000050;
        double transfer = (req.op == OpType::READ) 
            ? req.size_bytes / (150.0 * 1024 * 1024)
            : req.size_bytes / (100.0 * 1024 * 1024);
        return base + transfer;
    }

public:
    void set_users(int n) override {
        flows_.assign(std::max(n, 0), {});
        priorities_.assign(flows_.size(), 1.0);
        next_user_ = 0;
    }

    void set_weights(const std::vector<double>& weights) override {
        if (flows_.empty()) return;
        priorities_.assign(flows_.size(), 1.0);
        for (size_t i = 0; i < priorities_.size() && i < weights.size(); ++i) {
            priorities_[i] = std::max(weights[i], 1e-6);
        }
    }

    void enqueue(const Request& r) override {
        if (r.user_id < 0 || r.user_id >= static_cast<int>(flows_.size()))
            return;
        flows_[r.user_id].queue.push_back(r);
    }

    std::optional<int> pick_user(double now) override {
        if (flows_.empty()) return std::nullopt;

        // Count active flows and check if we have enough samples for reliable slowdowns
        int active_count = 0;
        int flows_with_samples = 0;
        double min_slowdown = std::numeric_limits<double>::max();
        double max_slowdown = 0.0;
        
        for (const auto& flow : flows_) {
            if (!flow.queue.empty()) {
                active_count++;
                // Only consider slowdown if we have enough samples (at least 10 requests)
                if (flow.completed_requests >= 10) {
                    flows_with_samples++;
                    min_slowdown = std::min(min_slowdown, flow.estimated_slowdown);
                    max_slowdown = std::max(max_slowdown, flow.estimated_slowdown);
                }
            }
        }
        
        if (active_count == 0) return std::nullopt;
        
        // If not enough samples yet, use pure round-robin (warmup phase)
        // This prevents early scheduling decisions from creating artificial differences
        if (flows_with_samples < active_count) {
            for (int i = 0; i < static_cast<int>(flows_.size()); ++i) {
                int uid = (next_user_ + i) % flows_.size();
                if (!flows_[uid].queue.empty()) {
                    next_user_ = (uid + 1) % flows_.size();
                    return uid;
                }
            }
        }
        
        // Calculate current fairness estimate
        double fairness_ratio = (max_slowdown > 0) ? min_slowdown / max_slowdown : 1.0;
        
        // If slowdowns are similar (fairness_ratio > threshold), use simple round-robin
        // This provides stability in symmetric workloads
        if (fairness_ratio > (1.0 - fairness_threshold_)) {
            // Round-robin among active flows
            for (int i = 0; i < static_cast<int>(flows_.size()); ++i) {
                int uid = (next_user_ + i) % flows_.size();
                if (!flows_[uid].queue.empty()) {
                    next_user_ = (uid + 1) % flows_.size();
                    return uid;
                }
            }
        }
        
        // Otherwise, prioritize flows with HIGHER slowdowns to equalize
        int best_uid = -1;
        double best_score = -1.0;

        for (int uid = 0; uid < static_cast<int>(flows_.size()); ++uid) {
            const FlowStats& flow = flows_[uid];
            if (flow.queue.empty()) continue;

            // Score = priority * slowdown (higher slowdown = higher priority)
            // Use log scale to prevent extreme differences
            double slowdown_factor = 1.0 + std::log1p(flow.estimated_slowdown);
            double score = priority_for(uid) * slowdown_factor;
            
            // Aging factor to prevent starvation
            const Request& front_req = flow.queue.front();
            double wait_time = now - front_req.arrival_ts;
            if (wait_time > 0.0001) {  // > 100us wait
                score *= (1.0 + std::log1p(wait_time * 1000));  // Log-scale aging
            }

            if (score > best_score) {
                best_score = score;
                best_uid = uid;
            }
        }

        if (best_uid >= 0) {
            next_user_ = (best_uid + 1) % flows_.size();
        }
        return best_uid >= 0 ? std::optional<int>(best_uid) : std::nullopt;
    }

    std::optional<Request> pop(int uid) override {
        if (uid < 0 || uid >= static_cast<int>(flows_.size()) || flows_[uid].queue.empty())
            return std::nullopt;
        Request req = flows_[uid].queue.front();
        flows_[uid].queue.pop_front();
        return req;
    }

    bool empty() const override {
        for (const auto& flow : flows_)
            if (!flow.queue.empty()) return false;
        return true;
    }

    void on_request_finished(const Request& req) override {
        if (req.user_id < 0 || req.user_id >= static_cast<int>(flows_.size()))
            return;
        
        FlowStats& flow = flows_[req.user_id];
        flow.completed_requests++;
        
        // Calculate actual response time
        double actual_rt = req.finish_ts - req.arrival_ts;
        if (actual_rt <= 0) actual_rt = 0.0001;
        
        // Update estimated "alone" RT
        double alone_rt = estimate_alone_rt(req);
        flow.estimated_alone_rt = (1.0 - slowdown_alpha_) * flow.estimated_alone_rt 
                                + slowdown_alpha_ * alone_rt;
        
        // Update estimated slowdown: actual_rt / alone_rt
        if (flow.estimated_alone_rt > 0) {
            double instant_slowdown = actual_rt / flow.estimated_alone_rt;
            instant_slowdown = std::clamp(instant_slowdown, 0.1, 1000.0);
            flow.estimated_slowdown = (1.0 - slowdown_alpha_) * flow.estimated_slowdown 
                                    + slowdown_alpha_ * instant_slowdown;
        }
    }
    
    // === Slowdown Fairness Metrics ===
    
    double get_min_slowdown() const {
        double min_sd = std::numeric_limits<double>::max();
        for (const auto& flow : flows_) {
            if (flow.completed_requests >= 10) {
                min_sd = std::min(min_sd, flow.estimated_slowdown);
            }
        }
        return (min_sd == std::numeric_limits<double>::max()) ? 1.0 : min_sd;
    }
    
    double get_max_slowdown() const {
        double max_sd = 0.0;
        for (const auto& flow : flows_) {
            if (flow.completed_requests >= 10) {
                max_sd = std::max(max_sd, flow.estimated_slowdown);
            }
        }
        return (max_sd == 0.0) ? 1.0 : max_sd;
    }
    
    double get_avg_slowdown() const {
        double sum = 0.0;
        int count = 0;
        for (const auto& flow : flows_) {
            if (flow.completed_requests >= 10) {
                sum += flow.estimated_slowdown;
                count++;
            }
        }
        return (count > 0) ? sum / count : 1.0;
    }
    
    // Slowdown Fairness = min(slowdown) / max(slowdown)
    // Range: 0.0 (unfair) to 1.0 (perfectly fair)
    double get_slowdown_fairness() const {
        double min_sd = get_min_slowdown();
        double max_sd = get_max_slowdown();
        return (max_sd > 0) ? min_sd / max_sd : 1.0;
    }
    
    // Get per-user slowdowns for detailed analysis
    std::vector<double> get_per_user_slowdowns() const {
        std::vector<double> slowdowns;
        for (const auto& flow : flows_) {
            slowdowns.push_back(flow.estimated_slowdown);
        }
        return slowdowns;
    }
};

// StartGapScheduler rotates logical-to-physical user mapping to simulate SGFS.
class StartGapScheduler : public Scheduler {
    std::unique_ptr<Scheduler> base_;
    int rotate_every_ = 200;
    int gap_ = 1;
    int rotate_count_ = 0;
    int start_ = 0;
    int users_ = 0;
    std::unordered_map<int, int> remap_;

public:
    explicit StartGapScheduler(std::unique_ptr<Scheduler> base)
        : base_(std::move(base)) {}

    void set_users(int n) override {
        users_ = std::max(n, 0);
        base_->set_users(users_);
        remap_.clear();
        rotate_count_ = 0;
        start_ = 0;
    }

    void set_weights(const std::vector<double>& w) override {
        base_->set_weights(w);
    }

    void set_quantum(double q) override {
        base_->set_quantum(q);
    }

    void enqueue(const Request& r) override {
        base_->enqueue(r);
        detail::sched_debug("[sgfs enqueue] uid=", r.user_id);
    }

    std::optional<int> pick_user(double now) override {
        if (users_ == 0) return std::nullopt;

        auto uid = base_->pick_user(now);
        if (!uid) return std::nullopt;

        if (rotate_every_ > 0 && ++rotate_count_ >= rotate_every_) {
            if (users_ > 0) start_ = (start_ + gap_) % users_;
            rotate_count_ = 0;
        }

        int mapped = users_ > 0 ? ( (*uid + start_) % users_) : *uid;
        remap_[mapped] = *uid;
        detail::sched_debug("[sgfs pick] logical=", mapped, " physical=", *uid,
                            " start=", start_, " rotate_count=", rotate_count_);
        return mapped;
    }

    std::optional<Request> pop(int uid) override {
        int actual = uid;
        auto it = remap_.find(uid);
        if (it != remap_.end()) {
            actual = it->second;
            remap_.erase(it);
        }
        detail::sched_debug("[sgfs pop] logical=", uid, " physical=", actual);
        return base_->pop(actual);
    }

    bool empty() const override {
        return base_->empty();
    }

    void on_request_finished(const Request& req) override {
        base_->on_request_finished(req);
    }

    void set_start_gap(int rotate_every, int gap) {
        rotate_every_ = std::max(1, rotate_every);
        gap_ = std::max(1, gap);
    }
};

// WearAwareScheduler: Combines fairness scheduling with wear leveling
// 
// This scheduler extends FLIN's fairness-aware approach with wear-aware
// block allocation and scheduling. It aims to:
// 1. Maintain fairness across tenants (slowdown balancing)
// 2. Separate hot and cold data to different blocks
// 3. Balance wear across all blocks to extend SSD lifetime
//
// Key mechanisms:
// - Hot/Cold classification using EWMA of write frequency
// - Wear-aware block allocation (hot data to worn blocks, cold to fresh)
// - Wear bias in user selection (penalize users targeting worn blocks)
class WearAwareScheduler : public Scheduler {
    struct FlowState {
        std::deque<Request> queue;
        
        // FLIN-style statistics
        double ewma_intensity = 0.0;
        double ewma_read_ratio = 0.5;
        uint64_t completed_requests = 0;
        double total_service_time = 0.0;
        double total_wait_time = 0.0;
        double estimated_alone_rt = 0.001;
        double estimated_slowdown = 1.0;
        
        // Wear tracking per flow
        uint64_t total_writes = 0;
        double avg_write_freq = 0.0;
        double last_write_ts = 0.0;
    };
    
    std::vector<FlowState> flows_;
    WearMonitor wear_monitor_;
    WearConfig wear_config_;
    
    // FLIN parameters
    double intensity_alpha_ = 0.1;
    double read_alpha_ = 0.1;
    double slowdown_alpha_ = 0.05;
    int warmup_requests_ = 10;
    double fairness_threshold_ = 0.3;
    
    // Round-robin fallback
    int next_rr_ = 0;
    
public:
    explicit WearAwareScheduler(const WearConfig& config = WearConfig{})
        : wear_config_(config)
        , wear_monitor_(config)
    {}
    
    void set_users(int n) override {
        flows_.assign(std::max(n, 0), FlowState{});
    }
    
    void set_wear_config(const WearConfig& config) {
        wear_config_ = config;
        wear_monitor_ = WearMonitor(config);
    }
    
    void enqueue(const Request& r) override {
        if (r.user_id < 0 || r.user_id >= static_cast<int>(flows_.size()))
            return;
        
        auto& flow = flows_[r.user_id];
        
        // Update intensity EWMA
        double dt = r.arrival_ts - (flow.queue.empty() ? 0.0 : flow.queue.back().arrival_ts);
        if (dt > 0) {
            double inst_intensity = 1.0 / dt;
            flow.ewma_intensity = intensity_alpha_ * inst_intensity + 
                                  (1.0 - intensity_alpha_) * flow.ewma_intensity;
        }
        
        // Update read ratio EWMA
        double is_read = (r.op == OpType::READ) ? 1.0 : 0.0;
        flow.ewma_read_ratio = read_alpha_ * is_read + 
                               (1.0 - read_alpha_) * flow.ewma_read_ratio;
        
        // Track writes for hot/cold classification
        if (r.op == OpType::WRITE) {
            wear_monitor_.record_write(r.lba, r.arrival_ts);
            flow.total_writes++;
            
            // Update write frequency
            if (flow.last_write_ts > 0) {
                double write_dt = r.arrival_ts - flow.last_write_ts;
                if (write_dt > 0) {
                    double inst_freq = 1.0 / write_dt;
                    flow.avg_write_freq = 0.1 * inst_freq + 0.9 * flow.avg_write_freq;
                }
            }
            flow.last_write_ts = r.arrival_ts;
        }
        
        // Make a mutable copy to potentially assign block
        Request req = r;
        
        // For writes, assign a block based on hot/cold classification
        if (req.op == OpType::WRITE) {
            bool is_hot = wear_monitor_.is_hot_address(req.lba);
            auto block = wear_monitor_.allocate_block(is_hot);
            if (block) {
                req.block_id = *block;
            }
        }
        
        flow.queue.push_back(req);
        
        detail::sched_debug("[wear enqueue] uid=", r.user_id, 
                            " lba=", r.lba, " hot=", wear_monitor_.is_hot_address(r.lba),
                            " block=", req.block_id);
    }
    
    std::optional<int> pick_user(double now) override {
        if (flows_.empty()) return std::nullopt;
        
        // Check if we need fairness intervention
        bool needs_fairness = false;
        double min_sd = std::numeric_limits<double>::infinity();
        double max_sd = 0.0;
        int active_flows = 0;
        
        for (int uid = 0; uid < static_cast<int>(flows_.size()); ++uid) {
            auto& flow = flows_[uid];
            if (flow.queue.empty()) continue;
            active_flows++;
            
            // During warmup, use RR
            if (flow.completed_requests < static_cast<uint64_t>(warmup_requests_)) {
                needs_fairness = true;
                break;
            }
            
            min_sd = std::min(min_sd, flow.estimated_slowdown);
            max_sd = std::max(max_sd, flow.estimated_slowdown);
        }
        
        if (active_flows == 0) return std::nullopt;
        
        // Check slowdown fairness
        if (max_sd > 0 && (min_sd / max_sd) < (1.0 - fairness_threshold_)) {
            needs_fairness = true;
        }
        
        // If fairness is already good, use RR
        if (!needs_fairness) {
            for (int i = 0; i < static_cast<int>(flows_.size()); ++i) {
                int candidate = (next_rr_ + i) % flows_.size();
                if (!flows_[candidate].queue.empty()) {
                    next_rr_ = (candidate + 1) % flows_.size();
                    return candidate;
                }
            }
            return std::nullopt;
        }
        
        // Main wear-aware fairness scheduling
        int best_uid = -1;
        double best_score = -std::numeric_limits<double>::infinity();
        
        for (int uid = 0; uid < static_cast<int>(flows_.size()); ++uid) {
            auto& flow = flows_[uid];
            if (flow.queue.empty()) continue;
            
            // Base score: slowdown factor (higher slowdown = higher priority)
            double slowdown_factor = 1.0 + std::log1p(flow.estimated_slowdown);
            
            // Read preference (protect reads from write interference)
            double read_boost = 1.0 + 0.5 * flow.ewma_read_ratio;
            
            // Wear bias: prefer users whose writes target less-worn blocks
            double wear_bias = 1.0;
            if (!flow.queue.empty() && flow.queue.front().op == OpType::WRITE) {
                uint32_t block_id = flow.queue.front().block_id;
                wear_bias = wear_monitor_.get_wear_bias(block_id);
            }
            
            // Combined score
            double score = slowdown_factor * read_boost * wear_bias;
            
            if (score > best_score) {
                best_score = score;
                best_uid = uid;
            }
        }
        
        if (best_uid < 0) return std::nullopt;
        next_rr_ = (best_uid + 1) % flows_.size();
        
        detail::sched_debug("[wear pick] uid=", best_uid, " score=", best_score);
        return best_uid;
    }
    
    std::optional<Request> pop(int uid) override {
        if (uid < 0 || uid >= static_cast<int>(flows_.size()) || flows_[uid].queue.empty())
            return std::nullopt;
        
        Request req = flows_[uid].queue.front();
        flows_[uid].queue.pop_front();
        return req;
    }
    
    bool empty() const override {
        for (const auto& f : flows_)
            if (!f.queue.empty()) return false;
        return true;
    }
    
    void on_request_finished(const Request& req) override {
        if (req.user_id < 0 || req.user_id >= static_cast<int>(flows_.size()))
            return;
        
        auto& flow = flows_[req.user_id];
        
        double latency = req.finish_ts - req.arrival_ts;
        double service_time = req.finish_ts - req.start_ts;
        double wait_time = req.start_ts - req.arrival_ts;
        
        flow.total_service_time += service_time;
        flow.total_wait_time += wait_time;
        flow.completed_requests++;
        
        // Update estimated alone RT (service time only, no contention)
        flow.estimated_alone_rt = slowdown_alpha_ * service_time +
                                  (1.0 - slowdown_alpha_) * flow.estimated_alone_rt;
        
        // Update estimated slowdown
        if (flow.estimated_alone_rt > 0) {
            double inst_slowdown = latency / flow.estimated_alone_rt;
            flow.estimated_slowdown = slowdown_alpha_ * inst_slowdown +
                                      (1.0 - slowdown_alpha_) * flow.estimated_slowdown;
        }
        
        // For writes, simulate block page write and potential erase
        if (req.op == OpType::WRITE) {
            // Calculate number of pages written based on request size
            // Use configured page_size (default 4096 = 4KB)
            uint32_t page_size = wear_config_.page_size > 0 ? wear_config_.page_size : 4096;
            uint32_t pages_written = (req.size_bytes + page_size - 1) / page_size;
            if (pages_written == 0) pages_written = 1;
            
            // DEBUG: Print first few writes to verify
            static int debug_count = 0;
            if (debug_count < 5) {
                std::cerr << "[DEBUG WRITE] size=" << req.size_bytes 
                          << " pages=" << pages_written 
                          << " block=" << req.block_id
                          << " pages_per_block=" << wear_config_.pages_per_block
                          << std::endl;
                debug_count++;
            }
            
            // Write pages and check for block fills
            for (uint32_t i = 0; i < pages_written; ++i) {
                wear_monitor_.write_page(req.block_id);
                
                // Check if block is full after each page write
                const auto& block_stats = wear_monitor_.get_block_stats(req.block_id);
                if (block_stats.valid_pages >= wear_config_.pages_per_block) {
                    wear_monitor_.record_erase(req.block_id, req.finish_ts);
                    // DEBUG: Print erase events
                    static int erase_debug = 0;
                    if (erase_debug < 10) {
                        std::cerr << "[DEBUG ERASE] block=" << req.block_id 
                                  << " total_erases=" << wear_monitor_.total_erases()
                                  << std::endl;
                        erase_debug++;
                    }
                }
            }
        }
        
        // For reads, track chip load for migration decisions
        if (req.op == OpType::READ) {
            wear_monitor_.record_read(req.block_id);
            
            // Check for migration opportunity (read-intensive data to less loaded chip)
            auto migration_target = wear_monitor_.suggest_migration(req.block_id);
            if (migration_target) {
                wear_monitor_.execute_migration(req.block_id, *migration_target);
            }
        }
    }
    
    // ===== Wear statistics accessors =====
    
    const WearMonitor& wear_monitor() const { return wear_monitor_; }
    
    double get_wear_variance() const {
        return wear_monitor_.get_wear_variance();
    }
    
    double get_wear_stddev() const {
        return wear_monitor_.get_wear_stddev();
    }
    
    double get_average_erase_count() const {
        return wear_monitor_.get_average_erase_count();
    }
    
    uint64_t get_max_erase_count() const {
        return wear_monitor_.get_max_erase_count();
    }
    
    uint64_t get_min_erase_count() const {
        return wear_monitor_.get_min_erase_count();
    }
    
    double estimate_remaining_lifetime(double elapsed_time) const {
        return wear_monitor_.estimate_remaining_lifetime(elapsed_time);
    }
    
    // ===== Slowdown Fairness Metrics =====
    
    double get_min_slowdown() const {
        double min_sd = std::numeric_limits<double>::max();
        for (const auto& flow : flows_) {
            if (flow.completed_requests >= 10) {
                min_sd = std::min(min_sd, flow.estimated_slowdown);
            }
        }
        return (min_sd == std::numeric_limits<double>::max()) ? 1.0 : min_sd;
    }
    
    double get_max_slowdown() const {
        double max_sd = 0.0;
        for (const auto& flow : flows_) {
            if (flow.completed_requests >= 10) {
                max_sd = std::max(max_sd, flow.estimated_slowdown);
            }
        }
        return (max_sd == 0.0) ? 1.0 : max_sd;
    }
    
    double get_avg_slowdown() const {
        double sum = 0.0;
        int count = 0;
        for (const auto& flow : flows_) {
            if (flow.completed_requests >= 10) {
                sum += flow.estimated_slowdown;
                count++;
            }
        }
        return (count > 0) ? sum / count : 1.0;
    }
    
    // Slowdown Fairness = min(slowdown) / max(slowdown)
    // Range: 0.0 (unfair) to 1.0 (perfectly fair)
    double get_slowdown_fairness() const {
        double min_sd = get_min_slowdown();
        double max_sd = get_max_slowdown();
        return (max_sd > 0) ? min_sd / max_sd : 1.0;
    }
    
    std::vector<double> get_per_user_slowdowns() const {
        std::vector<double> slowdowns;
        for (const auto& flow : flows_) {
            slowdowns.push_back(flow.estimated_slowdown);
        }
        return slowdowns;
    }
};

} // namespace ssd
