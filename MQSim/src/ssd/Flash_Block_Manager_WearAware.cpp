#include "Flash_Block_Manager_WearAware.h"
#include "Stats.h"
#include "../sim/Engine.h"

namespace SSD_Components
{
	Flash_Block_Manager_WearAware::Flash_Block_Manager_WearAware(
		GC_and_WL_Unit_Base* gc_and_wl_unit,
		unsigned int max_allowed_block_erase_count,
		unsigned int total_concurrent_streams_no,
		unsigned int channel_count, unsigned int chip_no_per_channel,
		unsigned int die_no_per_chip, unsigned int plane_no_per_die,
		unsigned int block_no_per_plane, unsigned int page_no_per_block,
		double hot_cold_threshold, double ewma_alpha)
		: Flash_Block_Manager_Base(gc_and_wl_unit, max_allowed_block_erase_count, 
			total_concurrent_streams_no, channel_count, chip_no_per_channel, 
			die_no_per_chip, plane_no_per_die, block_no_per_plane, page_no_per_block),
		  hot_cold_threshold_(hot_cold_threshold),
		  ewma_alpha_(ewma_alpha)
	{
	}

	Flash_Block_Manager_WearAware::~Flash_Block_Manager_WearAware()
	{
	}

	void Flash_Block_Manager_WearAware::Record_write_for_lba(LPA_type lba, sim_time_type current_time)
	{
		auto& stats = lba_stats_[lba];
		
		// Calculate time since last write (in seconds)
		double time_diff = (current_time - stats.last_write_time) / 1e9;  // ns to seconds
		if (time_diff <= 0) time_diff = 0.001;
		
		// Update EWMA frequency
		double instant_freq = 1.0 / time_diff;
		if (stats.write_count == 0) {
			stats.ewma_frequency = instant_freq;
		} else {
			stats.ewma_frequency = ewma_alpha_ * instant_freq + 
				(1.0 - ewma_alpha_) * stats.ewma_frequency;
		}
		
		stats.write_count++;
		stats.last_write_time = current_time;
	}

	bool Flash_Block_Manager_WearAware::Is_hot_lba(LPA_type lba) const
	{
		auto it = lba_stats_.find(lba);
		if (it == lba_stats_.end()) return false;
		
		// Require at least 3 writes before classifying as hot
		if (it->second.write_count < 3) return false;
		
		return it->second.ewma_frequency > hot_cold_threshold_;
	}

	Block_Pool_Slot_Type* Flash_Block_Manager_WearAware::Get_wear_aware_free_block(
		PlaneBookKeepingType* plane_record, stream_id_type stream_id, 
		bool for_mapping_data, bool is_hot_data)
	{
		if (plane_record->Free_block_pool.size() == 0) {
			PRINT_ERROR("Requesting a free block from an empty pool!")
		}

		Block_Pool_Slot_Type* new_block = NULL;
		
		// ============ WEAR-AWARE BLOCK ALLOCATION (per thesis design) ============
		// Hot data → Already-worn (HIGH erase count) blocks
		//   - Hot data will be overwritten soon anyway
		//   - When overwritten, the block gets erased
		//   - Wear rotates among all worn blocks
		//
		// Cold data → Fresh (LOW erase count) blocks
		//   - Cold data stays for a long time
		//   - Utilizes underused blocks
		//   - Prevents fresh blocks from sitting idle
		//
		// Result: All blocks reach end-of-life together
		// =========================================================================
		
		if (is_hot_data) {
			// HOT DATA: Select block with HIGHEST erase count (already-worn)
			auto it = plane_record->Free_block_pool.rbegin();  // Reverse iterator = highest
			new_block = it->second;
			
			// Find and erase this entry from the multimap
			for (auto fwd_it = plane_record->Free_block_pool.begin(); 
				 fwd_it != plane_record->Free_block_pool.end(); ++fwd_it) {
				if (fwd_it->second == new_block) {
					plane_record->Free_block_pool.erase(fwd_it);
					break;
				}
			}
			hot_writes_++;
		} else {
			// COLD DATA: Select block with LOWEST erase count (fresh)
			new_block = plane_record->Free_block_pool.begin()->second;
			plane_record->Free_block_pool.erase(plane_record->Free_block_pool.begin());
			cold_writes_++;
		}
		
		new_block->Stream_id = stream_id;
		new_block->Holds_mapping_data = for_mapping_data;
		plane_record->Block_usage_history.push(new_block->BlockID);
		
		return new_block;
	}

	void Flash_Block_Manager_WearAware::Allocate_block_and_page_in_plane_for_user_write(
		const stream_id_type stream_id, NVM::FlashMemory::Physical_Page_Address& page_address, bool is_hot_data)
	{
		PlaneBookKeepingType* plane_record = &plane_manager[page_address.ChannelID]
			[page_address.ChipID][page_address.DieID][page_address.PlaneID];
		
		plane_record->Valid_pages_count++;
		plane_record->Free_pages_count--;
		
		page_address.BlockID = plane_record->Data_wf[stream_id]->BlockID;
		page_address.PageID = plane_record->Data_wf[stream_id]->Current_page_write_index++;
		program_transaction_issued(page_address);

		// Check if current write frontier block is full
		if (plane_record->Data_wf[stream_id]->Current_page_write_index == pages_no_per_block) {
			// Use the hot/cold classification from Address_Mapping_Unit
			// HOT data -> high-wear blocks, COLD data -> low-wear blocks
			if (is_hot_data) {
				hot_block_allocations_++;
			} else {
				cold_block_allocations_++;
			}
			plane_record->Data_wf[stream_id] = Get_wear_aware_free_block(
				plane_record, stream_id, false, is_hot_data);
			gc_and_wl_unit->Check_gc_required(plane_record->Get_free_block_pool_size(), page_address);
		}

		plane_record->Check_bookkeeping_correctness(page_address);
	}

	void Flash_Block_Manager_WearAware::Allocate_block_and_page_in_plane_for_gc_write(
		const stream_id_type stream_id, NVM::FlashMemory::Physical_Page_Address& page_address)
	{
		PlaneBookKeepingType* plane_record = &plane_manager[page_address.ChannelID]
			[page_address.ChipID][page_address.DieID][page_address.PlaneID];
		
		plane_record->Valid_pages_count++;
		plane_record->Free_pages_count--;
		
		page_address.BlockID = plane_record->GC_wf[stream_id]->BlockID;
		page_address.PageID = plane_record->GC_wf[stream_id]->Current_page_write_index++;

		if (plane_record->GC_wf[stream_id]->Current_page_write_index == pages_no_per_block) {
			// GC writes are typically cold (moved data)
			plane_record->GC_wf[stream_id] = Get_wear_aware_free_block(
				plane_record, stream_id, false, false);
			gc_and_wl_unit->Check_gc_required(plane_record->Get_free_block_pool_size(), page_address);
		}
		
		plane_record->Check_bookkeeping_correctness(page_address);
	}

	void Flash_Block_Manager_WearAware::Allocate_Pages_in_block_and_invalidate_remaining_for_preconditioning(
		const stream_id_type stream_id, 
		const NVM::FlashMemory::Physical_Page_Address& plane_address, 
		std::vector<NVM::FlashMemory::Physical_Page_Address>& page_addresses)
	{
		if (page_addresses.size() > pages_no_per_block) {
			PRINT_ERROR("Error while precondition a physical block: the size of the address list is larger than the pages_no_per_block!")
		}

		PlaneBookKeepingType* plane_record = &plane_manager[plane_address.ChannelID]
			[plane_address.ChipID][plane_address.DieID][plane_address.PlaneID];
		
		if (plane_record->Data_wf[stream_id]->Current_page_write_index > 0) {
			PRINT_ERROR("Illegal operation: the Allocate_Pages_in_block_and_invalidate_remaining_for_preconditioning function should be executed for an erased block!")
		}

		// Assign physical addresses
		for (size_t i = 0; i < page_addresses.size(); i++) {
			plane_record->Valid_pages_count++;
			plane_record->Free_pages_count--;
			page_addresses[i].BlockID = plane_record->Data_wf[stream_id]->BlockID;
			page_addresses[i].PageID = plane_record->Data_wf[stream_id]->Current_page_write_index++;
			plane_record->Check_bookkeeping_correctness(page_addresses[i]);
		}

		// Invalidate the remaining pages in the block
		NVM::FlashMemory::Physical_Page_Address target_address(plane_address);
		while (plane_record->Data_wf[stream_id]->Current_page_write_index < pages_no_per_block) {
			plane_record->Free_pages_count--;
			target_address.BlockID = plane_record->Data_wf[stream_id]->BlockID;
			target_address.PageID = plane_record->Data_wf[stream_id]->Current_page_write_index++;
			Invalidate_page_in_block_for_preconditioning(stream_id, target_address);
			plane_record->Check_bookkeeping_correctness(plane_address);
		}

		// Update the write frontier (preconditioning is typically cold)
		plane_record->Data_wf[stream_id] = Get_wear_aware_free_block(
			plane_record, stream_id, false, false);
	}

	void Flash_Block_Manager_WearAware::Allocate_block_and_page_in_plane_for_translation_write(
		const stream_id_type streamID, 
		NVM::FlashMemory::Physical_Page_Address& page_address, bool is_for_gc)
	{
		PlaneBookKeepingType* plane_record = &plane_manager[page_address.ChannelID]
			[page_address.ChipID][page_address.DieID][page_address.PlaneID];
		
		plane_record->Valid_pages_count++;
		plane_record->Free_pages_count--;
		page_address.BlockID = plane_record->Translation_wf[streamID]->BlockID;
		page_address.PageID = plane_record->Translation_wf[streamID]->Current_page_write_index++;
		program_transaction_issued(page_address);

		if (plane_record->Translation_wf[streamID]->Current_page_write_index == pages_no_per_block) {
			// Translation data is typically cold (metadata)
			plane_record->Translation_wf[streamID] = Get_wear_aware_free_block(
				plane_record, streamID, true, false);
			if (!is_for_gc) {
				gc_and_wl_unit->Check_gc_required(plane_record->Get_free_block_pool_size(), page_address);
			}
		}
		
		plane_record->Check_bookkeeping_correctness(page_address);
	}

	void Flash_Block_Manager_WearAware::Invalidate_page_in_block(
		const stream_id_type stream_id, 
		const NVM::FlashMemory::Physical_Page_Address& page_address)
	{
		PlaneBookKeepingType* plane_record = &plane_manager[page_address.ChannelID]
			[page_address.ChipID][page_address.DieID][page_address.PlaneID];
		
		plane_record->Invalid_pages_count++;
		plane_record->Valid_pages_count--;
		
		if (plane_record->Blocks[page_address.BlockID].Stream_id != stream_id) {
			PRINT_ERROR("Inconsistent status in the Invalidate_page_in_block function! The accessed block is not allocated to stream " << stream_id)
		}
		
		plane_record->Blocks[page_address.BlockID].Invalid_page_count++;
		plane_record->Blocks[page_address.BlockID].Invalid_page_bitmap[page_address.PageID / 64] |= 
			((uint64_t)0x1) << (page_address.PageID % 64);
	}

	void Flash_Block_Manager_WearAware::Invalidate_page_in_block_for_preconditioning(
		const stream_id_type stream_id, 
		const NVM::FlashMemory::Physical_Page_Address& page_address)
	{
		PlaneBookKeepingType* plane_record = &plane_manager[page_address.ChannelID]
			[page_address.ChipID][page_address.DieID][page_address.PlaneID];
		
		plane_record->Invalid_pages_count++;
		
		if (plane_record->Blocks[page_address.BlockID].Stream_id != stream_id) {
			PRINT_ERROR("Inconsistent status in the Invalidate_page_in_block function! The accessed block is not allocated to stream " << stream_id)
		}
		
		plane_record->Blocks[page_address.BlockID].Invalid_page_count++;
		plane_record->Blocks[page_address.BlockID].Invalid_page_bitmap[page_address.PageID / 64] |= 
			((uint64_t)0x1) << (page_address.PageID % 64);
	}

	void Flash_Block_Manager_WearAware::Add_erased_block_to_pool(
		const NVM::FlashMemory::Physical_Page_Address& block_address)
	{
		PlaneBookKeepingType* plane_record = &plane_manager[block_address.ChannelID]
			[block_address.ChipID][block_address.DieID][block_address.PlaneID];
		
		Block_Pool_Slot_Type* block = &(plane_record->Blocks[block_address.BlockID]);
		plane_record->Free_pages_count += block->Invalid_page_count;
		plane_record->Invalid_pages_count -= block->Invalid_page_count;

		Stats::Block_erase_histogram[block_address.ChannelID][block_address.ChipID]
			[block_address.DieID][block_address.PlaneID][block->Erase_count]--;
		block->Erase();
		Stats::Block_erase_histogram[block_address.ChannelID][block_address.ChipID]
			[block_address.DieID][block_address.PlaneID][block->Erase_count]++;
		
		// Always use dynamic wear leveling (sorted by erase count)
		plane_record->Add_to_free_block_pool(block, true);
		plane_record->Check_bookkeeping_correctness(block_address);
	}

	unsigned int Flash_Block_Manager_WearAware::Get_pool_size(
		const NVM::FlashMemory::Physical_Page_Address& plane_address)
	{
		return (unsigned int)plane_manager[plane_address.ChannelID][plane_address.ChipID]
			[plane_address.DieID][plane_address.PlaneID].Free_block_pool.size();
	}
}

