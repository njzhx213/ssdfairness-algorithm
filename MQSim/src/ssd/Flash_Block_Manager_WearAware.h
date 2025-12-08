#ifndef FLASH_BLOCK_MANAGER_WEAR_AWARE_H
#define FLASH_BLOCK_MANAGER_WEAR_AWARE_H

#include <list>
#include <unordered_map>
#include "Flash_Block_Manager_Base.h"
#include "../nvm_chip/flash_memory/FlashTypes.h"
#include "../nvm_chip/flash_memory/Physical_Page_Address.h"

namespace SSD_Components
{
	// LBA write frequency tracking for hot/cold classification
	struct LBA_Write_Stats
	{
		uint64_t write_count = 0;
		double ewma_frequency = 0.0;
		sim_time_type last_write_time = 0;
	};

	/*
	* Flash_Block_Manager_WearAware: Wear-Aware Block Manager
	* 
	* Implements hot/cold data separation with wear-aware block allocation:
	* - Hot data (frequently written) -> High-wear blocks (will be erased anyway)
	* - Cold data (rarely written) -> Low-wear blocks (extends SSD lifetime)
	* 
	* This is the FTL-level implementation of the wear-aware algorithm.
	*/
	class Flash_Block_Manager_WearAware : public Flash_Block_Manager_Base
	{
	public:
		Flash_Block_Manager_WearAware(GC_and_WL_Unit_Base* gc_and_wl_unit, 
			unsigned int max_allowed_block_erase_count, 
			unsigned int total_concurrent_streams_no,
			unsigned int channel_count, unsigned int chip_no_per_channel, 
			unsigned int die_no_per_chip, unsigned int plane_no_per_die,
			unsigned int block_no_per_plane, unsigned int page_no_per_block,
			double hot_cold_threshold = 0.001,    // Frequency threshold for hot classification
			double ewma_alpha = 0.1);             // EWMA smoothing factor
		
		~Flash_Block_Manager_WearAware();
		
		// Override block allocation for wear-aware behavior
		void Allocate_block_and_page_in_plane_for_user_write(const stream_id_type stream_id, 
			NVM::FlashMemory::Physical_Page_Address& address, bool is_hot_data = false) override;
		void Allocate_block_and_page_in_plane_for_gc_write(const stream_id_type stream_id, 
			NVM::FlashMemory::Physical_Page_Address& address) override;
		void Allocate_Pages_in_block_and_invalidate_remaining_for_preconditioning(
			const stream_id_type stream_id, 
			const NVM::FlashMemory::Physical_Page_Address& plane_address, 
			std::vector<NVM::FlashMemory::Physical_Page_Address>& page_addresses) override;
		void Allocate_block_and_page_in_plane_for_translation_write(
			const stream_id_type stream_id, 
			NVM::FlashMemory::Physical_Page_Address& address, bool is_for_gc) override;
		void Invalidate_page_in_block(const stream_id_type streamID, 
			const NVM::FlashMemory::Physical_Page_Address& address) override;
		void Invalidate_page_in_block_for_preconditioning(const stream_id_type streamID, 
			const NVM::FlashMemory::Physical_Page_Address& address) override;
		void Add_erased_block_to_pool(const NVM::FlashMemory::Physical_Page_Address& address) override;
		unsigned int Get_pool_size(const NVM::FlashMemory::Physical_Page_Address& plane_address) override;
		
		// Hot/cold classification interface (called by Address_Mapping_Unit)
		void Record_write_for_lba(LPA_type lba, sim_time_type current_time);
		bool Is_hot_lba(LPA_type lba) const;
		
		// Statistics
		uint64_t Get_hot_writes() const { return hot_writes_; }
		uint64_t Get_cold_writes() const { return cold_writes_; }
		uint64_t Get_hot_block_allocations() const { return hot_block_allocations_; }
		uint64_t Get_cold_block_allocations() const { return cold_block_allocations_; }
		
	private:
		// Get a free block based on hot/cold classification
		Block_Pool_Slot_Type* Get_wear_aware_free_block(PlaneBookKeepingType* plane_record, 
			stream_id_type stream_id, bool for_mapping_data, bool is_hot_data);
		
		// Hot/cold tracking
		std::unordered_map<LPA_type, LBA_Write_Stats> lba_stats_;
		double hot_cold_threshold_;
		double ewma_alpha_;
		
		// Statistics
		uint64_t hot_writes_ = 0;
		uint64_t cold_writes_ = 0;
		uint64_t hot_block_allocations_ = 0;
		uint64_t cold_block_allocations_ = 0;
	};
}

#endif // !FLASH_BLOCK_MANAGER_WEAR_AWARE_H

