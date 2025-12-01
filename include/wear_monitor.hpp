// SPDX-License-Identifier: MIT
// Wear Monitor and FTL Wear Leveling Layer
// 
// This module tracks flash block wear (erase counts) and implements
// wear-aware block allocation strategies.

#pragma once

#include <cstdint>
#include <vector>
#include <unordered_map>
#include <algorithm>
#include <cmath>
#include <optional>

namespace ssd {

// Configuration for wear-aware scheduling
struct WearConfig {
    // Number of physical blocks in the SSD
    uint32_t num_blocks = 1024;
    
    // Maximum P/E cycles before block failure (typical TLC: 1000-3000)
    uint32_t max_pe_cycles = 3000;
    
    // Threshold for classifying hot data (writes per window)
    uint32_t hot_threshold = 10;
    
    // Time window for hot/cold classification (seconds)
    double classification_window = 1.0;
    
    // EWMA alpha for write frequency tracking
    double ewma_alpha = 0.1;
    
    // Wear bias strength in scheduling (0.0 = ignore wear, 1.0 = full weight)
    double wear_bias_strength = 0.5;
    
    // Pages per block (typical: 256-512)
    uint32_t pages_per_block = 256;
    
    // Page size in bytes (typical: 4KB-16KB)
    uint32_t page_size = 4096;
    
    // === Physical parallelism ===
    
    // Number of chips/channels for parallelism
    uint32_t num_chips = 4;
    
    // Blocks per chip (num_blocks should = num_chips * blocks_per_chip)
    uint32_t blocks_per_chip() const { return num_blocks / num_chips; }
    
    // Enable read-intensive data migration to balance chip load
    bool enable_chip_migration = true;
    
    // Read count threshold to trigger migration
    uint64_t read_migration_threshold = 1000;
    
    // === Anti-adversarial defenses ===
    
    // Max writes per user per time window (0 = unlimited)
    uint64_t max_writes_per_user_per_window = 0;
    
    // Time window for rate limiting (seconds)
    double rate_limit_window = 1.0;
    
    // Max erase count difference before triggering wear leveling migration
    uint64_t wear_threshold_for_migration = 100;
    
    // Enable hot address detection (sudden frequency spike)
    bool detect_hot_flip = true;
    
    // Threshold for hot flip detection (frequency multiplier)
    double hot_flip_threshold = 5.0;
};

// Statistics for a single physical block
struct BlockStats {
    uint64_t erase_count = 0;      // Number of P/E cycles
    uint64_t valid_pages = 0;       // Currently valid pages
    uint64_t invalid_pages = 0;     // Invalidated pages (garbage)
    double last_erase_time = 0.0;   // Timestamp of last erase
    bool is_hot_block = false;      // Allocated for hot data
    
    // Physical parallelism support
    uint32_t chip_id = 0;          // Which chip this block belongs to
    uint64_t read_count = 0;       // Read accesses (for migration decisions)
};

// Per-address write frequency tracking
struct AddressStats {
    uint64_t write_count = 0;       // Total writes to this LBA
    double ewma_frequency = 0.0;    // EWMA of write frequency
    double last_write_time = 0.0;   // Last write timestamp
    double baseline_frequency = 0.0; // Baseline for hot-flip detection
    bool hot_flip_detected = false; // Sudden frequency spike detected
};

// Per-user rate limiting stats
struct UserWriteStats {
    uint64_t writes_in_window = 0;  // Writes in current time window
    double window_start = 0.0;      // Start of current window
    uint64_t throttled_count = 0;   // Number of throttled requests
};

// Wear Monitor: tracks block wear and provides wear-aware allocation
class WearMonitor {
public:
    explicit WearMonitor(const WearConfig& config = WearConfig{})
        : config_(config)
        , blocks_(config.num_blocks)
        , hot_blocks_()
        , cold_blocks_()
        , chip_load_(config.num_chips, 0)
    {
        // Initialize all blocks with chip assignment
        uint32_t blocks_per_chip = config.blocks_per_chip();
        for (uint32_t i = 0; i < config.num_blocks; ++i) {
            blocks_[i].chip_id = i / blocks_per_chip;
            cold_blocks_.push_back(i);
        }
    }
    
    // ===== Block Wear Tracking =====
    
    // Record a block erase operation
    void record_erase(uint32_t block_id, double timestamp) {
        if (block_id >= blocks_.size()) return;
        blocks_[block_id].erase_count++;
        blocks_[block_id].last_erase_time = timestamp;
        blocks_[block_id].valid_pages = 0;
        blocks_[block_id].invalid_pages = 0;
        total_erases_++;
    }
    
    // Get erase count for a block
    uint64_t get_erase_count(uint32_t block_id) const {
        if (block_id >= blocks_.size()) return 0;
        return blocks_[block_id].erase_count;
    }
    
    // Get minimum erase count across all blocks
    uint64_t get_min_erase_count() const {
        if (blocks_.empty()) return 0;
        uint64_t min_count = UINT64_MAX;
        for (const auto& b : blocks_) {
            min_count = std::min(min_count, b.erase_count);
        }
        return min_count == UINT64_MAX ? 0 : min_count;
    }
    
    // Get maximum erase count across all blocks
    uint64_t get_max_erase_count() const {
        uint64_t max_count = 0;
        for (const auto& b : blocks_) {
            max_count = std::max(max_count, b.erase_count);
        }
        return max_count;
    }
    
    // ===== Hot/Cold Data Classification =====
    
    // Update write frequency for a logical address
    void record_write(uint64_t lba, double timestamp) {
        auto& stats = address_stats_[lba];
        
        // Calculate time since last write
        double time_diff = timestamp - stats.last_write_time;
        if (time_diff <= 0) time_diff = 0.001; // Avoid division by zero
        
        // Update EWMA frequency (writes per second)
        double instant_freq = 1.0 / time_diff;
        if (stats.write_count == 0) {
            stats.ewma_frequency = instant_freq;
            stats.baseline_frequency = instant_freq;
        } else {
            double old_freq = stats.ewma_frequency;
            stats.ewma_frequency = config_.ewma_alpha * instant_freq + 
                                   (1.0 - config_.ewma_alpha) * stats.ewma_frequency;
            
            // Hot-flip detection: sudden spike in frequency
            if (config_.detect_hot_flip && stats.baseline_frequency > 0) {
                double freq_ratio = stats.ewma_frequency / stats.baseline_frequency;
                if (freq_ratio > config_.hot_flip_threshold) {
                    stats.hot_flip_detected = true;
                    hot_flip_count_++;
                }
            }
            
            // Slowly update baseline (very slow EWMA)
            stats.baseline_frequency = 0.01 * old_freq + 0.99 * stats.baseline_frequency;
        }
        
        stats.write_count++;
        stats.last_write_time = timestamp;
    }
    
    // Check if a user's writes should be throttled
    bool should_throttle_user(int user_id, double timestamp) {
        if (config_.max_writes_per_user_per_window == 0) return false;
        
        auto& user_stats = user_write_stats_[user_id];
        
        // Reset window if expired
        if (timestamp - user_stats.window_start > config_.rate_limit_window) {
            user_stats.window_start = timestamp;
            user_stats.writes_in_window = 0;
        }
        
        if (user_stats.writes_in_window >= config_.max_writes_per_user_per_window) {
            user_stats.throttled_count++;
            return true;
        }
        
        user_stats.writes_in_window++;
        return false;
    }
    
    // Get throttled count for a user
    uint64_t get_throttled_count(int user_id) const {
        auto it = user_write_stats_.find(user_id);
        if (it == user_write_stats_.end()) return 0;
        return it->second.throttled_count;
    }
    
    // Get total hot flip detections
    uint64_t get_hot_flip_count() const { return hot_flip_count_; }
    
    // Check if an address is "hot" (frequently written)
    bool is_hot_address(uint64_t lba) const {
        auto it = address_stats_.find(lba);
        if (it == address_stats_.end()) return false;
        
        // FIX: Require at least 3 writes before classifying as hot
        // This prevents first-time writes from being classified as hot
        // due to high instantaneous frequency
        if (it->second.write_count < 3) return false;
        
        // Hot if EWMA frequency exceeds threshold
        return it->second.ewma_frequency > config_.hot_threshold;
    }
    
    // Get the write frequency for an address
    double get_write_frequency(uint64_t lba) const {
        auto it = address_stats_.find(lba);
        if (it == address_stats_.end()) return 0.0;
        return it->second.ewma_frequency;
    }
    
    // ===== Wear-Aware Block Allocation =====
    
    // Allocate a block for hot or cold data
    // Returns block_id, or nullopt if no suitable block available
    std::optional<uint32_t> allocate_block(bool for_hot_data) {
        if (for_hot_data) {
            return allocate_hot_block();
        } else {
            return allocate_cold_block();
        }
    }
    
    // Calculate wear bias for a block (0.0 = most worn, 1.0 = least worn)
    double get_wear_bias(uint32_t block_id) const {
        if (block_id >= blocks_.size()) return 0.0;
        
        uint64_t max_erase = get_max_erase_count();
        if (max_erase == 0) return 1.0;
        
        uint64_t erase_count = blocks_[block_id].erase_count;
        return 1.0 - config_.wear_bias_strength * 
               (static_cast<double>(erase_count) / max_erase);
    }
    
    // ===== Wear Distribution Metrics =====
    
    // Calculate variance of erase counts (lower = better wear leveling)
    double get_wear_variance() const {
        if (blocks_.empty()) return 0.0;
        
        // Calculate mean
        double sum = 0.0;
        for (const auto& b : blocks_) {
            sum += b.erase_count;
        }
        double mean = sum / blocks_.size();
        
        // Calculate variance
        double variance = 0.0;
        for (const auto& b : blocks_) {
            double diff = b.erase_count - mean;
            variance += diff * diff;
        }
        return variance / blocks_.size();
    }
    
    // Calculate standard deviation of erase counts
    double get_wear_stddev() const {
        return std::sqrt(get_wear_variance());
    }
    
    // Calculate coefficient of variation (stddev / mean)
    double get_wear_cv() const {
        double mean = get_average_erase_count();
        if (mean == 0.0) return 0.0;
        return get_wear_stddev() / mean;
    }
    
    // Get average erase count
    double get_average_erase_count() const {
        if (blocks_.empty()) return 0.0;
        double sum = 0.0;
        for (const auto& b : blocks_) {
            sum += b.erase_count;
        }
        return sum / blocks_.size();
    }
    
    // Estimate remaining SSD lifetime (in simulated time units)
    double estimate_remaining_lifetime(double elapsed_time) const {
        if (elapsed_time <= 0 || total_erases_ == 0) return -1.0;
        
        // Find the most worn block
        uint64_t max_erase = get_max_erase_count();
        uint64_t remaining_cycles = config_.max_pe_cycles - max_erase;
        
        // Calculate erase rate (erases per time unit)
        double erase_rate = total_erases_ / elapsed_time;
        if (erase_rate <= 0) return -1.0;
        
        // Estimate time until most worn block fails
        return remaining_cycles / erase_rate;
    }
    
    // ===== Physical Parallelism & Chip Migration =====
    
    // Record a read to a block (for migration decisions)
    void record_read(uint32_t block_id) {
        if (block_id >= blocks_.size()) return;
        blocks_[block_id].read_count++;
        chip_load_[blocks_[block_id].chip_id]++;
    }
    
    // Get chip ID for a block
    uint32_t get_chip_id(uint32_t block_id) const {
        if (block_id >= blocks_.size()) return 0;
        return blocks_[block_id].chip_id;
    }
    
    // Get load (read count) for a chip
    uint64_t get_chip_load(uint32_t chip_id) const {
        if (chip_id >= chip_load_.size()) return 0;
        return chip_load_[chip_id];
    }
    
    // Find the least loaded chip
    uint32_t get_least_loaded_chip() const {
        uint32_t best_chip = 0;
        uint64_t min_load = UINT64_MAX;
        for (uint32_t i = 0; i < chip_load_.size(); ++i) {
            if (chip_load_[i] < min_load) {
                min_load = chip_load_[i];
                best_chip = i;
            }
        }
        return best_chip;
    }
    
    // Check if a block should be migrated (read-intensive data to less loaded chip)
    // Returns target block_id on another chip, or nullopt if no migration needed
    std::optional<uint32_t> suggest_migration(uint32_t block_id) const {
        if (!config_.enable_chip_migration) return std::nullopt;
        if (block_id >= blocks_.size()) return std::nullopt;
        
        const auto& block = blocks_[block_id];
        
        // Only migrate if read count exceeds threshold
        if (block.read_count < config_.read_migration_threshold) return std::nullopt;
        
        // Find the least loaded chip
        uint32_t target_chip = get_least_loaded_chip();
        if (target_chip == block.chip_id) return std::nullopt;
        
        // Check if load imbalance is significant (>20% difference)
        uint64_t current_chip_load = chip_load_[block.chip_id];
        uint64_t target_chip_load = chip_load_[target_chip];
        if (current_chip_load < target_chip_load * 1.2) return std::nullopt;
        
        // Find a block on target chip with low wear and space
        uint32_t blocks_per_chip = config_.blocks_per_chip();
        uint32_t start = target_chip * blocks_per_chip;
        uint32_t end = start + blocks_per_chip;
        
        uint32_t best_target = UINT32_MAX;
        uint64_t min_wear = UINT64_MAX;
        for (uint32_t i = start; i < end && i < blocks_.size(); ++i) {
            if (blocks_[i].valid_pages >= config_.pages_per_block) continue;
            if (blocks_[i].erase_count < min_wear) {
                min_wear = blocks_[i].erase_count;
                best_target = i;
            }
        }
        
        if (best_target == UINT32_MAX) return std::nullopt;
        return best_target;
    }
    
    // Execute migration: update logical-to-physical mapping
    void execute_migration(uint32_t from_block, uint32_t to_block) {
        if (from_block >= blocks_.size() || to_block >= blocks_.size()) return;
        
        // Transfer read count to new location
        blocks_[to_block].read_count = blocks_[from_block].read_count;
        blocks_[from_block].read_count = 0;
        
        // Update chip loads
        uint32_t from_chip = blocks_[from_block].chip_id;
        uint32_t to_chip = blocks_[to_block].chip_id;
        if (chip_load_[from_chip] >= blocks_[from_block].read_count) {
            chip_load_[from_chip] -= blocks_[to_block].read_count;
        }
        chip_load_[to_chip] += blocks_[to_block].read_count;
        
        migration_count_++;
    }
    
    // Get migration statistics
    uint64_t get_migration_count() const { return migration_count_; }
    
    // Get chip load variance (lower = better balance)
    double get_chip_load_variance() const {
        if (chip_load_.empty()) return 0.0;
        double sum = 0.0;
        for (uint64_t load : chip_load_) sum += load;
        double mean = sum / chip_load_.size();
        
        double variance = 0.0;
        for (uint64_t load : chip_load_) {
            double diff = load - mean;
            variance += diff * diff;
        }
        return variance / chip_load_.size();
    }
    
    // ===== Garbage Collection Support =====
    
    // Mark a page as invalid (for GC tracking)
    void invalidate_page(uint32_t block_id) {
        if (block_id >= blocks_.size()) return;
        if (blocks_[block_id].valid_pages > 0) {
            blocks_[block_id].valid_pages--;
            blocks_[block_id].invalid_pages++;
        }
    }
    
    // Write a page to a block
    void write_page(uint32_t block_id) {
        if (block_id >= blocks_.size()) return;
        blocks_[block_id].valid_pages++;
    }
    
    // Select a victim block for garbage collection
    // Strategy: prefer blocks with high wear for hot data, low wear for cold
    std::optional<uint32_t> select_gc_victim(bool for_hot_data) {
        uint32_t best_block = UINT32_MAX;
        double best_score = -1.0;
        
        for (uint32_t i = 0; i < blocks_.size(); ++i) {
            const auto& b = blocks_[i];
            
            // Skip blocks with no garbage
            if (b.invalid_pages == 0) continue;
            
            // Score: ratio of invalid pages (higher = more garbage)
            double garbage_ratio = static_cast<double>(b.invalid_pages) / 
                                   config_.pages_per_block;
            
            // For hot data: prefer high-wear blocks (they'll be erased anyway)
            // For cold data: prefer low-wear blocks (spread wear)
            double wear_factor = static_cast<double>(b.erase_count) / 
                                (get_max_erase_count() + 1);
            
            double score;
            if (for_hot_data) {
                score = garbage_ratio * (0.5 + 0.5 * wear_factor);
            } else {
                score = garbage_ratio * (1.0 - 0.5 * wear_factor);
            }
            
            if (score > best_score) {
                best_score = score;
                best_block = i;
            }
        }
        
        if (best_block == UINT32_MAX) return std::nullopt;
        return best_block;
    }
    
    // ===== Accessors =====
    
    const WearConfig& config() const { return config_; }
    size_t num_blocks() const { return blocks_.size(); }
    uint64_t total_erases() const { return total_erases_; }
    
    const BlockStats& get_block_stats(uint32_t block_id) const {
        static BlockStats empty;
        if (block_id >= blocks_.size()) return empty;
        return blocks_[block_id];
    }

private:
    // Allocate a block for hot data (prefer high-wear blocks)
    std::optional<uint32_t> allocate_hot_block() {
        // Strategy: for hot data, use blocks that are already worn
        // This concentrates wear on fewer blocks
        uint32_t best_block = UINT32_MAX;
        uint64_t max_erase = 0;
        bool found_any = false;
        
        for (uint32_t i = 0; i < blocks_.size(); ++i) {
            // Skip if block is at max capacity
            if (blocks_[i].valid_pages >= config_.pages_per_block) continue;
            
            // Skip if block is near end of life
            if (blocks_[i].erase_count >= config_.max_pe_cycles * 0.95) continue;
            
            // FIX: Use >= instead of > to handle initial case where all erase_count=0
            // Also track if we found any valid block
            if (!found_any || blocks_[i].erase_count >= max_erase) {
                max_erase = blocks_[i].erase_count;
                best_block = i;
                found_any = true;
            }
        }
        
        if (best_block == UINT32_MAX) return std::nullopt;
        blocks_[best_block].is_hot_block = true;
        return best_block;
    }
    
    // Allocate a block for cold data (prefer low-wear blocks)
    std::optional<uint32_t> allocate_cold_block() {
        // Strategy: for cold data, use blocks with least wear
        // This spreads wear across all blocks
        
        // FIX: Use round-robin among blocks with minimum erase count
        // to spread writes evenly across fresh blocks
        uint64_t min_erase = UINT64_MAX;
        
        // First pass: find minimum erase count
        for (uint32_t i = 0; i < blocks_.size(); ++i) {
            if (blocks_[i].valid_pages >= config_.pages_per_block) continue;
            if (blocks_[i].erase_count >= config_.max_pe_cycles * 0.95) continue;
            min_erase = std::min(min_erase, blocks_[i].erase_count);
        }
        
        if (min_erase == UINT64_MAX) return std::nullopt;
        
        // Second pass: round-robin among blocks with min erase count
        // Use cold_alloc_index_ to rotate through available blocks
        uint32_t start = cold_alloc_index_ % blocks_.size();
        for (uint32_t offset = 0; offset < blocks_.size(); ++offset) {
            uint32_t i = (start + offset) % blocks_.size();
            
            if (blocks_[i].valid_pages >= config_.pages_per_block) continue;
            if (blocks_[i].erase_count >= config_.max_pe_cycles * 0.95) continue;
            
            if (blocks_[i].erase_count == min_erase) {
                blocks_[i].is_hot_block = false;
                cold_alloc_index_ = i + 1;  // Next time start from next block
                return i;
            }
        }
        
        return std::nullopt;
    }
    
    WearConfig config_;
    std::vector<BlockStats> blocks_;
    std::vector<uint32_t> hot_blocks_;   // Blocks allocated for hot data
    std::vector<uint32_t> cold_blocks_;  // Blocks allocated for cold data
    std::unordered_map<uint64_t, AddressStats> address_stats_;
    std::unordered_map<int, UserWriteStats> user_write_stats_;  // Per-user rate limiting
    uint64_t total_erases_ = 0;
    uint64_t hot_flip_count_ = 0;  // Number of hot-flip attacks detected
    uint32_t cold_alloc_index_ = 0;  // Round-robin index for cold block allocation
    
    // Physical parallelism
    std::vector<uint64_t> chip_load_;    // Read load per chip
    uint64_t migration_count_ = 0;       // Number of migrations performed
};

} // namespace ssd

