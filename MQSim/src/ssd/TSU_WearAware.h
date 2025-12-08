#ifndef TSU_WEAR_AWARE_H
#define TSU_WEAR_AWARE_H

#include <list>
#include <set>
#include <vector>
#include <unordered_map>
#include "TSU_Base.h"
#include "NVM_Transaction_Flash.h"
#include "NVM_PHY_ONFI_NVDDR2.h"
#include "FTL.h"

namespace SSD_Components
{
	class FTL;

	// Flow monitoring unit for FLIN-style fairness tracking
	struct WearAware_Flow_Monitoring_Unit
	{
		unsigned int Serviced_read_requests_history;
		unsigned int Serviced_read_requests_recent;
		unsigned int Serviced_read_requests_total;
		unsigned int Serviced_write_requests_history;
		unsigned int Serviced_write_requests_recent;
		unsigned int Serviced_write_requests_total;
		double Sum_read_slowdown;
		double Sum_write_slowdown;
		
		// Wear-aware extensions
		uint64_t total_writes;           // Total write count for this flow
		double avg_write_freq;           // Average write frequency
		double last_write_ts;            // Timestamp of last write
		bool is_hot_flow;                // Hot/cold classification
	};

	// Block wear information (simulated like original simulator)
	struct BlockWearInfo
	{
		uint64_t erase_count = 0;       // P/E cycles
		uint64_t valid_pages = 0;       // Currently valid pages
		uint64_t invalid_pages = 0;     // Invalidated pages (garbage)
		bool is_hot_block = false;      // Allocated for hot data
		unsigned int channel_id;
		unsigned int chip_id;
		unsigned int die_id;
		unsigned int plane_id;
		unsigned int block_id;
	};
	
	// Address write frequency tracking (for hot/cold classification)
	struct LBAWriteInfo
	{
		uint64_t write_count = 0;
		double ewma_frequency = 0.0;
		double last_write_time = 0.0;
	};

	/*
	* TSU_WearAware: Wear-Aware Transaction Scheduling Unit
	* 
	* Combines FLIN's fairness-aware scheduling with wear-aware optimizations:
	* 1. FLIN-style slowdown-based fairness for transaction ordering
	* 2. Wear bias factor to favor flows targeting less-worn blocks
	* 3. Hot/cold flow classification to guide scheduling decisions
	* 4. Wear-aware transaction prioritization
	*/
	class TSU_WearAware : public TSU_Base
	{
	public:
		TSU_WearAware(const sim_object_id_type& id, FTL* ftl, NVM_PHY_ONFI_NVDDR2* NVMController, 
			const unsigned int channel_count, const unsigned int chip_no_per_channel, 
			const unsigned int die_no_per_chip, const unsigned int plane_no_per_die, 
			unsigned int flash_page_size,
			const sim_time_type flow_classification_epoch, 
			const unsigned int alpha_read, const unsigned int alpha_write,
			const unsigned int no_of_priority_classes, const stream_id_type max_flow_id, 
			const unsigned int* stream_count_per_priority_class, 
			stream_id_type** stream_ids_per_priority_class,
			const double f_thr,
			const double wear_bias,              // New: wear bias factor [0.0, 1.0]
			const double hot_cold_threshold,     // New: threshold for hot/cold classification
			const sim_time_type WriteReasonableSuspensionTimeForRead,
			const sim_time_type EraseReasonableSuspensionTimeForRead,
			const sim_time_type EraseReasonableSuspensionTimeForWrite,
			const bool EraseSuspensionEnabled, const bool ProgramSuspensionEnabled);
		~TSU_WearAware();
		
		void Prepare_for_transaction_submit();
		void Submit_transaction(NVM_Transaction_Flash* transaction);
		void Schedule();

		void Start_simulation();
		void Validate_simulation_config();
		void Execute_simulator_event(MQSimEngine::Sim_Event*);
		void Report_results_in_XML(std::string name_prefix, Utils::XmlWriter& xmlwriter);
		
		// Wear statistics access
		double Get_wear_variance() const;
		double Get_max_erase_count() const;
		double Get_min_erase_count() const;
		double Get_avg_erase_count() const;

	private:
		// FLIN components (inherited from TSU_FLIN design)
		unsigned int* stream_count_per_priority_class;
		stream_id_type** stream_ids_per_priority_class;
		WearAware_Flow_Monitoring_Unit**** flow_activity_info;
		sim_time_type flow_classification_epoch;
		unsigned int alpha_read_for_epoch, alpha_write_for_epoch;
		unsigned int no_of_priority_classes;
		double F_thr;  // Fairness threshold
		
		std::set<stream_id_type> ***low_intensity_class_read, ***low_intensity_class_write;
		std::list<NVM_Transaction_Flash*>::iterator*** head_high_read;
		std::list<NVM_Transaction_Flash*>::iterator*** head_high_write;
		
		Flash_Transaction_Queue*** UserReadTRQueue;
		NVM_Transaction_Flash_RD**** Read_slot;
		Flash_Transaction_Queue*** UserWriteTRQueue;
		NVM_Transaction_Flash_WR**** Write_slot;
		Flash_Transaction_Queue** GCReadTRQueue;
		Flash_Transaction_Queue** GCWriteTRQueue;
		Flash_Transaction_Queue** GCEraseTRQueue;
		Flash_Transaction_Queue** MappingReadTRQueue;
		Flash_Transaction_Queue** MappingWriteTRQueue;

		// Wear-aware extensions
		double wear_bias_;                // Weight for wear-aware scheduling [0.0 = pure FLIN, 1.0 = pure wear]
		double hot_cold_threshold_;       // Threshold for hot/cold classification (writes/sec)
		stream_id_type max_flow_id_;
		
		// Block wear tracking (simulated like original simulator)
		std::vector<std::vector<std::vector<BlockWearInfo>>> block_wear_info_;  // [channel][chip][block]
		uint64_t total_erase_count_;
		uint64_t max_erase_count_;
		uint64_t min_erase_count_;
		uint64_t pages_per_block_;
		uint64_t blocks_per_chip_;
		
		// LBA write frequency tracking for hot/cold classification
		std::unordered_map<uint64_t, LBAWriteInfo> lba_write_stats_;
		double ewma_alpha_ = 0.1;  // EWMA smoothing factor
		
		// Simulated wear methods (like original simulator)
		void simulate_write_operation(NVM_Transaction_Flash* transaction);
		bool is_hot_lba(uint64_t lba) const;
		uint32_t allocate_block_for_write(unsigned int channel_id, unsigned int chip_id, bool for_hot_data);
		void simulate_block_erase(unsigned int channel_id, unsigned int chip_id, uint32_t block_id);

		// FLIN-style methods
		void reorder_for_fairness(Flash_Transaction_Queue* queue, 
			std::list<NVM_Transaction_Flash*>::iterator start, 
			std::list<NVM_Transaction_Flash*>::iterator end);
		void estimate_alone_waiting_time(Flash_Transaction_Queue* queue, 
			std::list<NVM_Transaction_Flash*>::iterator position);
		double fairness_based_on_average_slowdown(unsigned int channel_id, unsigned int chip_id, 
			unsigned int priority_class, bool is_read, stream_id_type& flow_with_max_average_slowdown);
		void move_forward(Flash_Transaction_Queue* queue, 
			std::list<NVM_Transaction_Flash*>::iterator TRnew_pos, 
			std::list<NVM_Transaction_Flash*>::iterator ultimate_posistion);
		
		// Wear-aware methods (Thesis formula: score = slowdown × read_boost × wear_bias)
		double compute_wear_bias_multiplier(NVM_Transaction_Flash* transaction);
		void update_flow_wear_stats(stream_id_type stream_id, unsigned int channel_id, 
			unsigned int chip_id, unsigned int priority_class, bool is_write);
		void classify_hot_cold_flows();
		double get_combined_priority(NVM_Transaction_Flash* transaction, double slowdown_score);
		
		// Service methods
		bool service_read_transaction(NVM::FlashMemory::Flash_Chip* chip);
		bool service_write_transaction(NVM::FlashMemory::Flash_Chip* chip);
		bool service_erase_transaction(NVM::FlashMemory::Flash_Chip* chip);
		
		// Scheduling turn management
		void initialize_scheduling_turns();
		std::vector<unsigned int> scheduling_turn_assignments_read, scheduling_turn_assignments_write;
		int current_turn_read, current_turn_write;
	};
}

#endif // TSU_WEAR_AWARE_H

