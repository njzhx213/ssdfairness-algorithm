#pragma once

#include "types.hpp"

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace ssd {

// Wear leveling metrics (integrated from WearMonitor)
struct WearMetrics {
    uint64_t total_erases = 0;
    uint64_t min_erase_count = 0;
    uint64_t max_erase_count = 0;
    double avg_erase_count = 0.0;
    double erase_variance = 0.0;
    double erase_stddev = 0.0;
    double wear_cv = 0.0;
    double estimated_lifetime = -1.0;
    double erase_rate = 0.0;
    uint32_t num_blocks = 0;
    uint32_t num_chips = 0;
    uint64_t hot_flip_detected = 0;
    uint64_t migration_count = 0;
    double chip_load_variance = 0.0;
};

// Metrics collects per-user throughput and latency statistics.
class Metrics {
public:
    explicit Metrics(int num_users = 0);

    void reset(int num_users);

    // on_finish ingests a completed request and updates aggregates.
    void on_finish(const Request& req);

    // avg_latency returns the mean latency (seconds) for |user_id|.
    double avg_latency(int user_id) const;
    // avg_throughput_bytes_per_s returns per-user throughput derived from latency sums.
    double avg_throughput_bytes_per_s(int user_id) const;
    // total_bytes returns the accumulated bytes served by |user_id|.
    uint64_t total_bytes(int user_id) const;
    // completed returns the number of finished requests for |user_id|.
    size_t completed(int user_id) const;
    // users returns the number of tracked users.
    int users() const { return static_cast<int>(stats_.size()); }

    // fairness_index blends throughput and latency fairness (Jain's metric on each).
    double fairness_index() const;
    // throughput_fairness_index returns Jain's fairness on served bytes.
    double throughput_fairness_index() const;
    // latency_fairness_index returns Jain's fairness on inverse avg latency.
    double latency_fairness_index() const;
    
    // ===== Wear Leveling Metrics =====
    
    // Set wear metrics from WearAwareScheduler
    void set_wear_metrics(const WearMetrics& wear) { wear_metrics_ = wear; wear_available_ = true; }
    
    // Get wear metrics
    const WearMetrics& wear_metrics() const { return wear_metrics_; }
    bool has_wear_metrics() const { return wear_available_; }

    // Writes per-user stats to CSV. Returns true on success.
    // Now includes wear metrics if available.
    bool save_csv(const std::string& path) const;
    
    // Save comprehensive report (performance + wear)
    bool save_comprehensive_csv(const std::string& path, double simulation_time) const;

private:
    struct UserStats {
        size_t completed = 0;
        double total_latency = 0.0;
        uint64_t bytes = 0;
    };

    std::vector<UserStats> stats_;
    WearMetrics wear_metrics_;
    bool wear_available_ = false;

    double jain_index(const std::vector<double>& values) const;
};

} // namespace ssd
