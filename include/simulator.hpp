#pragma once

#include "metrics.hpp"
#include "scheduler.hpp"
#include "types.hpp"

#include <memory>
#include <string>
#include <vector>

namespace ssd {

struct SchedulerSettings {
    double quantum = 4096.0;
    std::vector<double> weights;
    int sgfs_rotate_every = 200;
    int sgfs_gap = 1;
};

struct SimulationOptions {
    SimConfig device_cfg;
    SchedulerSettings scheduler;
    std::string results_path = "results/results.csv";
    bool write_results = true;
};

// Wear leveling statistics (populated if WearAwareScheduler is used)
struct WearStats {
    bool available = false;
    uint64_t total_erases = 0;
    uint64_t min_erase_count = 0;
    uint64_t max_erase_count = 0;
    double avg_erase_count = 0.0;
    double erase_variance = 0.0;
    double erase_stddev = 0.0;
    double wear_cv = 0.0;
    double erase_rate = 0.0;
    double estimated_lifetime = -1.0;
    
    // Anti-adversarial stats
    uint64_t hot_flip_detected = 0;
    
    // Chip parallelism stats
    uint64_t migration_count = 0;
    double chip_load_variance = 0.0;
    uint32_t num_chips = 0;
    uint32_t num_blocks = 0;
    
    // Save wear stats to CSV file
    void save_csv(const std::string& path) const;
};

// Slowdown fairness statistics (for FLIN and WEAR schedulers)
struct SlowdownStats {
    bool available = false;
    double min_slowdown = 1.0;
    double max_slowdown = 1.0;
    double avg_slowdown = 1.0;
    double slowdown_fairness = 1.0;  // min/max, range [0,1], higher is better
    std::vector<double> per_user_slowdowns;
};

struct SimulationResult {
    Metrics metrics;
    double finished_at = 0.0;
    size_t completed_requests = 0;
    WearStats wear_stats;       // Wear leveling stats (if applicable)
    SlowdownStats slowdown_stats; // Slowdown fairness stats (for FLIN/WEAR)
};

// Simulator owns the event loop that drives requests through the device and
// scheduler. It can be reused with different schedulers or traces.
class Simulator {
public:
    explicit Simulator(SimulationOptions opts);

    SimulationResult run(std::unique_ptr<Scheduler> scheduler,
                         const std::vector<Request>& trace) const;

private:
    SimulationOptions opts_;
};

} // namespace ssd
