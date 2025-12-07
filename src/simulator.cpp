#include "simulator.hpp"

#include "events.hpp"
#include "scheduler_impl.hpp"
#include "ssd.hpp"

#include <fstream>
#include <stdexcept>
#include <utility>

namespace ssd {

// Save wear statistics to CSV
void WearStats::save_csv(const std::string& path) const {
    std::ofstream out(path);
    if (!out.is_open()) return;
    
    out << "metric,value,description\n";
    out << "total_erases," << total_erases << ",Total block erase operations\n";
    out << "min_erase_count," << min_erase_count << ",Minimum erases on any block\n";
    out << "max_erase_count," << max_erase_count << ",Maximum erases on any block\n";
    out << "avg_erase_count," << avg_erase_count << ",Average erases per block\n";
    out << "erase_variance," << erase_variance << ",Variance of erase counts (lower=better)\n";
    out << "erase_stddev," << erase_stddev << ",Standard deviation of erase counts\n";
    out << "wear_cv," << wear_cv << ",Coefficient of variation (stddev/mean)\n";
    out << "erase_rate_per_s," << erase_rate << ",Erases per second\n";
    out << "estimated_lifetime_s," << estimated_lifetime << ",Estimated remaining lifetime (seconds)\n";
    out << "num_blocks," << num_blocks << ",Number of physical blocks\n";
    out << "num_chips," << num_chips << ",Number of chips/channels\n";
    out << "hot_flip_detected," << hot_flip_detected << ",Hot-flip attacks detected\n";
    out << "migration_count," << migration_count << ",Block migrations performed\n";
    out << "chip_load_variance," << chip_load_variance << ",Variance of chip loads\n";
}

Simulator::Simulator(SimulationOptions opts) : opts_(std::move(opts)) {}

SimulationResult Simulator::run(std::unique_ptr<Scheduler> scheduler,
                                const std::vector<Request>& trace) const {
    if (!scheduler) {
        throw std::invalid_argument("Simulator::run requires a scheduler instance");
    }

    int num_users = 0;
    for (const auto& r : trace)
        if (r.user_id + 1 > num_users)
            num_users = r.user_id + 1;

    scheduler->set_users(num_users);
    scheduler->set_quantum(opts_.scheduler.quantum);
    if (!opts_.scheduler.weights.empty()) {
        scheduler->set_weights(opts_.scheduler.weights);
    }
    if (auto* sgfs = dynamic_cast<StartGapScheduler*>(scheduler.get())) {
        sgfs->set_start_gap(opts_.scheduler.sgfs_rotate_every, opts_.scheduler.sgfs_gap);
    }

    SSD device(opts_.device_cfg);
    EventQueue queue;
    Metrics metrics(num_users);
    
    // Universal wear tracking for ALL schedulers
    // This allows fair comparison of wear metrics across different scheduling algorithms
    WearConfig universal_wear_cfg;
    universal_wear_cfg.num_blocks = 1024;  // Default block count
    universal_wear_cfg.max_pe_cycles = 3000;
    universal_wear_cfg.pages_per_block = 256;
    universal_wear_cfg.page_size = 4096;
    WearMonitor universal_wear_monitor(universal_wear_cfg);
    
    // Check if this is a WearAwareScheduler (it has its own monitor)
    auto* wear_sched = dynamic_cast<WearAwareScheduler*>(scheduler.get());
    bool use_scheduler_monitor = (wear_sched != nullptr);

    size_t next_request = 0;
    double now = 0.0;
    size_t completed = 0;

    while (next_request < trace.size() || !scheduler->empty() || !queue.empty()) {
        while (next_request < trace.size() && trace[next_request].arrival_ts <= now) {
            scheduler->enqueue(trace[next_request]);
            ++next_request;
        }

        while (true) {
            int chan = device.first_free_channel(now);
            if (chan < 0) break;

            auto uid = scheduler->pick_user(now);
            if (!uid) break;

            auto req = scheduler->pop(*uid);
            if (!req) break;

            req->start_ts = now;
            req->finish_ts = device.dispatch(chan, *req, now);
            queue.push({ req->finish_ts, chan, *req });
        }

        if (!queue.empty()) {
            now = queue.top().time;
            auto ev = queue.pop();
            metrics.on_finish(ev.request);
            scheduler->on_request_finished(ev.request);
            
            // Universal wear tracking for non-WEAR schedulers
            // Simulates what would happen to SSD wear without wear-aware scheduling
            if (!use_scheduler_monitor && ev.request.op == OpType::WRITE) {
                // Simple sequential block allocation (simulates naive FTL)
                // Map LBA to block using simple modulo
                uint32_t block_id = (ev.request.lba / (universal_wear_cfg.pages_per_block * universal_wear_cfg.page_size)) 
                                    % universal_wear_cfg.num_blocks;
                
                // Write pages
                uint32_t pages_written = (ev.request.size_bytes + universal_wear_cfg.page_size - 1) / universal_wear_cfg.page_size;
                for (uint32_t i = 0; i < pages_written; ++i) {
                    universal_wear_monitor.write_page(block_id);
                    
                    // Check if block is full -> trigger erase
                    const auto& block_stats = universal_wear_monitor.get_block_stats(block_id);
                    if (block_stats.valid_pages >= universal_wear_cfg.pages_per_block) {
                        universal_wear_monitor.record_erase(block_id, ev.request.finish_ts);
                    }
                }
            }
            
            ++completed;
        } else if (next_request < trace.size()) {
            now = trace[next_request].arrival_ts;
        } else {
            break;
        }
    }

    // Collect wear statistics
    WearStats wear_stats;
    
    if (use_scheduler_monitor) {
        // Use WearAwareScheduler's monitor (has smart allocation)
        const auto& monitor = wear_sched->wear_monitor();
        wear_stats.available = true;
        wear_stats.total_erases = monitor.total_erases();
        wear_stats.min_erase_count = wear_sched->get_min_erase_count();
        wear_stats.max_erase_count = wear_sched->get_max_erase_count();
        wear_stats.avg_erase_count = wear_sched->get_average_erase_count();
        wear_stats.erase_variance = wear_sched->wear_monitor().get_wear_variance();
        wear_stats.erase_stddev = wear_sched->get_wear_stddev();
        wear_stats.wear_cv = wear_stats.avg_erase_count > 0 
            ? wear_stats.erase_stddev / wear_stats.avg_erase_count : 0.0;
        
        if (now > 0) {
            wear_stats.erase_rate = wear_stats.total_erases / now;
        }
        wear_stats.estimated_lifetime = wear_sched->estimate_remaining_lifetime(now);
        
        wear_stats.hot_flip_detected = monitor.get_hot_flip_count();
        wear_stats.migration_count = monitor.get_migration_count();
        wear_stats.chip_load_variance = monitor.get_chip_load_variance();
        wear_stats.num_chips = monitor.config().num_chips;
        wear_stats.num_blocks = monitor.config().num_blocks;
    } else {
        // Use universal monitor (simulates naive block allocation)
        wear_stats.available = true;
        wear_stats.total_erases = universal_wear_monitor.total_erases();
        wear_stats.min_erase_count = universal_wear_monitor.get_min_erase_count();
        wear_stats.max_erase_count = universal_wear_monitor.get_max_erase_count();
        wear_stats.avg_erase_count = universal_wear_monitor.get_average_erase_count();
        wear_stats.erase_variance = universal_wear_monitor.get_wear_variance();
        wear_stats.erase_stddev = universal_wear_monitor.get_wear_stddev();
        wear_stats.wear_cv = wear_stats.avg_erase_count > 0 
            ? wear_stats.erase_stddev / wear_stats.avg_erase_count : 0.0;
        
        if (now > 0) {
            wear_stats.erase_rate = wear_stats.total_erases / now;
        }
        wear_stats.estimated_lifetime = universal_wear_monitor.estimate_remaining_lifetime(now);
        
        wear_stats.hot_flip_detected = 0;
        wear_stats.migration_count = 0;
        wear_stats.chip_load_variance = 0;
        wear_stats.num_chips = universal_wear_cfg.num_chips;
        wear_stats.num_blocks = universal_wear_cfg.num_blocks;
    }
    
    // Integrate wear metrics into Metrics class
    WearMetrics wm;
    wm.total_erases = wear_stats.total_erases;
    wm.min_erase_count = wear_stats.min_erase_count;
    wm.max_erase_count = wear_stats.max_erase_count;
    wm.avg_erase_count = wear_stats.avg_erase_count;
    wm.erase_variance = wear_stats.erase_variance;
    wm.erase_stddev = wear_stats.erase_stddev;
    wm.wear_cv = wear_stats.wear_cv;
    wm.erase_rate = wear_stats.erase_rate;
    wm.estimated_lifetime = wear_stats.estimated_lifetime;
    wm.num_blocks = wear_stats.num_blocks;
    wm.num_chips = wear_stats.num_chips;
    wm.hot_flip_detected = wear_stats.hot_flip_detected;
    wm.migration_count = wear_stats.migration_count;
    wm.chip_load_variance = wear_stats.chip_load_variance;
    metrics.set_wear_metrics(wm);
    
    // Collect slowdown fairness statistics
    SlowdownStats slowdown_stats;
    
    // Try to get slowdown stats from WearAwareScheduler first
    if (wear_sched) {
        slowdown_stats.available = true;
        slowdown_stats.min_slowdown = wear_sched->get_min_slowdown();
        slowdown_stats.max_slowdown = wear_sched->get_max_slowdown();
        slowdown_stats.avg_slowdown = wear_sched->get_avg_slowdown();
        slowdown_stats.slowdown_fairness = wear_sched->get_slowdown_fairness();
        slowdown_stats.per_user_slowdowns = wear_sched->get_per_user_slowdowns();
    } else {
        // Try FlinScheduler
        auto* flin_sched = dynamic_cast<FlinScheduler*>(scheduler.get());
        if (flin_sched) {
            slowdown_stats.available = true;
            slowdown_stats.min_slowdown = flin_sched->get_min_slowdown();
            slowdown_stats.max_slowdown = flin_sched->get_max_slowdown();
            slowdown_stats.avg_slowdown = flin_sched->get_avg_slowdown();
            slowdown_stats.slowdown_fairness = flin_sched->get_slowdown_fairness();
            slowdown_stats.per_user_slowdowns = flin_sched->get_per_user_slowdowns();
        }
    }
    
    // Save results
    if (opts_.write_results && !opts_.results_path.empty()) {
        // Save comprehensive CSV with all metrics
        std::string comprehensive_path = opts_.results_path;
        auto pos = comprehensive_path.rfind('.');
        if (pos != std::string::npos) {
            comprehensive_path.insert(pos, "_comprehensive");
        } else {
            comprehensive_path += "_comprehensive.csv";
        }
        metrics.save_comprehensive_csv(comprehensive_path, now);
        
        // Also save legacy per-user CSV
        metrics.save_csv(opts_.results_path);
        
        // Save wear-only CSV for backwards compatibility
        if (wear_stats.available) {
            std::string wear_path = opts_.results_path;
            pos = wear_path.rfind('.');
            if (pos != std::string::npos) {
                wear_path.insert(pos, "_wear");
            } else {
                wear_path += "_wear.csv";
            }
            wear_stats.save_csv(wear_path);
        }
    }

    return SimulationResult{std::move(metrics), now, completed, wear_stats, slowdown_stats};
}

} // namespace ssd
