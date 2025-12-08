#include "TSU_WearAware.h"
#include "NVM_PHY_ONFI_NVDDR2.h"
#include <stack>
#include <cmath>
#include <algorithm>

namespace SSD_Components
{

	TSU_WearAware::TSU_WearAware(const sim_object_id_type& id, FTL* ftl, NVM_PHY_ONFI_NVDDR2* NVMController, 
		const unsigned int channel_count, const unsigned int chip_no_per_channel, 
		const unsigned int die_no_per_chip, const unsigned int plane_no_per_die, 
		unsigned int flash_page_size,
		const sim_time_type flow_classification_epoch, 
		const unsigned int alpha_read, const unsigned int alpha_write,
		const unsigned int no_of_priority_classes, const stream_id_type max_flow_id, 
		const unsigned int* stream_count_per_priority_class, 
		stream_id_type** stream_ids_per_priority_class,
		const double f_thr,
		const double wear_bias,
		const double hot_cold_threshold,
		const sim_time_type WriteReasonableSuspensionTimeForRead,
		const sim_time_type EraseReasonableSuspensionTimeForRead,
		const sim_time_type EraseReasonableSuspensionTimeForWrite,
		const bool EraseSuspensionEnabled, const bool ProgramSuspensionEnabled)
		: TSU_Base(id, ftl, NVMController, Flash_Scheduling_Type::WEAR_AWARE, channel_count, chip_no_per_channel, die_no_per_chip, plane_no_per_die,
			EraseSuspensionEnabled, ProgramSuspensionEnabled,
			WriteReasonableSuspensionTimeForRead, EraseReasonableSuspensionTimeForRead, EraseReasonableSuspensionTimeForWrite), 
		    flow_classification_epoch(flow_classification_epoch), 
		    no_of_priority_classes(no_of_priority_classes), 
		    F_thr(f_thr),
		    wear_bias_(wear_bias),
		    hot_cold_threshold_(hot_cold_threshold),
		    max_flow_id_(max_flow_id),
		    total_erase_count_(0),
		    max_erase_count_(0),
		    min_erase_count_(UINT64_MAX)
	{
		alpha_read_for_epoch = alpha_read / (channel_count * chip_no_per_channel) / flash_page_size;
		alpha_write_for_epoch = alpha_write / (channel_count * chip_no_per_channel) / flash_page_size;
		
		this->stream_count_per_priority_class = new unsigned int[no_of_priority_classes];
		this->stream_ids_per_priority_class = new stream_id_type*[no_of_priority_classes];
		for (unsigned int i = 0; i < no_of_priority_classes; i++)
		{
			this->stream_count_per_priority_class[i] = stream_count_per_priority_class[i];
			this->stream_ids_per_priority_class[i] = new stream_id_type[stream_count_per_priority_class[i]];
			for (stream_id_type stream_cntr = 0; stream_cntr < stream_count_per_priority_class[i]; stream_cntr++)
				this->stream_ids_per_priority_class[i][stream_cntr] = stream_ids_per_priority_class[i][stream_cntr];
		}
		
		// Initialize queues and monitoring structures
		UserReadTRQueue = new Flash_Transaction_Queue**[channel_count];
		Read_slot = new NVM_Transaction_Flash_RD***[channel_count];
		UserWriteTRQueue = new Flash_Transaction_Queue**[channel_count];
		Write_slot = new NVM_Transaction_Flash_WR***[channel_count];
		GCReadTRQueue = new Flash_Transaction_Queue*[channel_count];
		GCWriteTRQueue = new Flash_Transaction_Queue*[channel_count];
		GCEraseTRQueue = new Flash_Transaction_Queue*[channel_count];
		MappingReadTRQueue = new Flash_Transaction_Queue*[channel_count];
		MappingWriteTRQueue = new Flash_Transaction_Queue*[channel_count];
		flow_activity_info = new WearAware_Flow_Monitoring_Unit***[channel_count];
		low_intensity_class_read = new std::set<stream_id_type>**[channel_count];
		low_intensity_class_write = new std::set<stream_id_type>**[channel_count];
		head_high_read = new std::list<NVM_Transaction_Flash*>::iterator**[channel_count];
		head_high_write = new std::list<NVM_Transaction_Flash*>::iterator**[channel_count];
		
		for (unsigned int channel_id = 0; channel_id < channel_count; channel_id++)
		{
			UserReadTRQueue[channel_id] = new Flash_Transaction_Queue*[chip_no_per_channel];
			Read_slot[channel_id] = new NVM_Transaction_Flash_RD**[chip_no_per_channel];
			UserWriteTRQueue[channel_id] = new Flash_Transaction_Queue*[chip_no_per_channel];
			Write_slot[channel_id] = new NVM_Transaction_Flash_WR**[chip_no_per_channel];
			GCReadTRQueue[channel_id] = new Flash_Transaction_Queue[chip_no_per_channel];
			GCWriteTRQueue[channel_id] = new Flash_Transaction_Queue[chip_no_per_channel];
			GCEraseTRQueue[channel_id] = new Flash_Transaction_Queue[chip_no_per_channel];
			MappingReadTRQueue[channel_id] = new Flash_Transaction_Queue[chip_no_per_channel];
			MappingWriteTRQueue[channel_id] = new Flash_Transaction_Queue[chip_no_per_channel];
			flow_activity_info[channel_id] = new WearAware_Flow_Monitoring_Unit**[chip_no_per_channel];
			low_intensity_class_read[channel_id] = new std::set<stream_id_type>*[chip_no_per_channel];
			low_intensity_class_write[channel_id] = new std::set<stream_id_type>*[chip_no_per_channel];
			head_high_read[channel_id] = new std::list<NVM_Transaction_Flash*>::iterator*[chip_no_per_channel];
			head_high_write[channel_id] = new std::list<NVM_Transaction_Flash*>::iterator*[chip_no_per_channel];
				
			for (unsigned int chip_id = 0; chip_id < chip_no_per_channel; chip_id++)
			{
				UserReadTRQueue[channel_id][chip_id] = new Flash_Transaction_Queue[no_of_priority_classes];
				Read_slot[channel_id][chip_id] = new NVM_Transaction_Flash_RD*[no_of_priority_classes];
				UserWriteTRQueue[channel_id][chip_id] = new Flash_Transaction_Queue[no_of_priority_classes];
				Write_slot[channel_id][chip_id] = new NVM_Transaction_Flash_WR*[no_of_priority_classes];
				flow_activity_info[channel_id][chip_id] = new WearAware_Flow_Monitoring_Unit*[no_of_priority_classes];
				low_intensity_class_read[channel_id][chip_id] = new std::set<stream_id_type>[no_of_priority_classes];
				low_intensity_class_write[channel_id][chip_id] = new std::set<stream_id_type>[no_of_priority_classes];
				head_high_read[channel_id][chip_id] = new std::list<NVM_Transaction_Flash*>::iterator[no_of_priority_classes];
				head_high_write[channel_id][chip_id] = new std::list<NVM_Transaction_Flash*>::iterator[no_of_priority_classes];

				GCReadTRQueue[channel_id][chip_id].Set_id("GC_Read_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id) + "@");
				MappingReadTRQueue[channel_id][chip_id].Set_id("Mapping_Read_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id));
				MappingWriteTRQueue[channel_id][chip_id].Set_id("Mapping_Write_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id));
				GCWriteTRQueue[channel_id][chip_id].Set_id("GC_Write_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id));
				GCEraseTRQueue[channel_id][chip_id].Set_id("GC_Erase_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id));
				
				for (unsigned int pclass_id = 0; pclass_id < no_of_priority_classes; pclass_id++)
				{
					flow_activity_info[channel_id][chip_id][pclass_id] = new WearAware_Flow_Monitoring_Unit[max_flow_id];
					for (unsigned int stream_cntr = 0; stream_cntr < max_flow_id; stream_cntr++)
					{
						// FLIN stats
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_read_requests_history = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_read_requests_recent = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_write_requests_history = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_write_requests_recent = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_read_requests_total = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_write_requests_total = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Sum_read_slowdown = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Sum_write_slowdown = 0;
						
						// Wear-aware stats
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].total_writes = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].avg_write_freq = 0.0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].last_write_ts = 0.0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].is_hot_flow = false;
					}
					UserReadTRQueue[channel_id][chip_id][pclass_id].Set_id("User_Read_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id) + "@" + std::to_string(pclass_id));
					UserWriteTRQueue[channel_id][chip_id][pclass_id].Set_id("User_Write_TR_Queue@" + std::to_string(channel_id) + "@" + std::to_string(chip_id) + "@" + std::to_string(pclass_id));
					// Initialize head_high iterators to queue end (critical for FLIN logic!)
					head_high_read[channel_id][chip_id][pclass_id] = UserReadTRQueue[channel_id][chip_id][pclass_id].end();
					head_high_write[channel_id][chip_id][pclass_id] = UserWriteTRQueue[channel_id][chip_id][pclass_id].end();
				}
			}
		}

		initialize_scheduling_turns();
		
		// Initialize block wear simulation (like original simulator)
		// Use smaller pages_per_block to trigger erases with smaller workloads
		pages_per_block_ = 64;   // Reduced from 256 to see wear effects sooner
		blocks_per_chip_ = 256;  // Reduced for faster simulation
		
		block_wear_info_.resize(channel_count);
		for (unsigned int ch = 0; ch < channel_count; ch++) {
			block_wear_info_[ch].resize(chip_no_per_channel);
			for (unsigned int chip = 0; chip < chip_no_per_channel; chip++) {
				block_wear_info_[ch][chip].resize(blocks_per_chip_);
				for (uint32_t blk = 0; blk < blocks_per_chip_; blk++) {
					block_wear_info_[ch][chip][blk].erase_count = 0;
					block_wear_info_[ch][chip][blk].valid_pages = 0;
					block_wear_info_[ch][chip][blk].invalid_pages = 0;
					block_wear_info_[ch][chip][blk].is_hot_block = false;
					block_wear_info_[ch][chip][blk].channel_id = ch;
					block_wear_info_[ch][chip][blk].chip_id = chip;
					block_wear_info_[ch][chip][blk].block_id = blk;
				}
			}
		}
	}

	TSU_WearAware::~TSU_WearAware()
	{
		delete[] this->stream_count_per_priority_class;
		for (unsigned int channel_id = 0; channel_id < channel_count; channel_id++)
		{
			for (unsigned int chip_id = 0; chip_id < chip_no_per_channel; chip_id++)
			{
				delete[] UserReadTRQueue[channel_id][chip_id];
				delete[] Read_slot[channel_id][chip_id];
				delete[] UserWriteTRQueue[channel_id][chip_id];
				delete[] Write_slot[channel_id][chip_id];
				delete[] low_intensity_class_read[channel_id][chip_id];
				delete[] low_intensity_class_write[channel_id][chip_id];
				delete[] head_high_read[channel_id][chip_id];
				delete[] head_high_write[channel_id][chip_id];
				for (unsigned int pclass_id = 0; pclass_id < no_of_priority_classes; pclass_id++)
					delete[] flow_activity_info[channel_id][chip_id][pclass_id];
				delete[] flow_activity_info[channel_id][chip_id];
			}
			delete[] UserReadTRQueue[channel_id];
			delete[] Read_slot[channel_id];
			delete[] UserWriteTRQueue[channel_id];
			delete[] Write_slot[channel_id];
			delete[] GCReadTRQueue[channel_id];
			delete[] GCWriteTRQueue[channel_id];
			delete[] GCEraseTRQueue[channel_id];
			delete[] MappingReadTRQueue[channel_id];
			delete[] MappingWriteTRQueue[channel_id];
			delete[] low_intensity_class_read[channel_id];
			delete[] low_intensity_class_write[channel_id];
			delete[] head_high_read[channel_id];
			delete[] head_high_write[channel_id];
			delete[] flow_activity_info[channel_id];
		}
		delete[] UserReadTRQueue;
		delete[] Read_slot;
		delete[] UserWriteTRQueue;
		delete[] Write_slot;
		delete[] GCReadTRQueue;
		delete[] GCWriteTRQueue;
		delete[] GCEraseTRQueue;
		delete[] MappingReadTRQueue;
		delete[] MappingWriteTRQueue;
		delete[] low_intensity_class_read;
		delete[] low_intensity_class_write;
		delete[] head_high_read;
		delete[] head_high_write;
		delete[] flow_activity_info;
	}

	void TSU_WearAware::Start_simulation()
	{
		Simulator->Register_sim_event(flow_classification_epoch, this, 0, 0);
	}

	void TSU_WearAware::Validate_simulation_config() {}

	void TSU_WearAware::Execute_simulator_event(MQSimEngine::Sim_Event* ev)
	{
		// Check if simulation should stop (no more pending transactions)
		bool has_pending = false;
		for (unsigned int ch = 0; ch < channel_count && !has_pending; ch++) {
			for (unsigned int chip = 0; chip < chip_no_per_channel && !has_pending; chip++) {
				if (GCReadTRQueue[ch][chip].size() > 0 || GCWriteTRQueue[ch][chip].size() > 0 ||
					GCEraseTRQueue[ch][chip].size() > 0 || MappingReadTRQueue[ch][chip].size() > 0 ||
					MappingWriteTRQueue[ch][chip].size() > 0) {
					has_pending = true;
				}
				for (unsigned int p = 0; p < no_of_priority_classes && !has_pending; p++) {
					if (UserReadTRQueue[ch][chip][p].size() > 0 || UserWriteTRQueue[ch][chip][p].size() > 0) {
						has_pending = true;
					}
				}
			}
		}
		// Only continue periodic events if there's still work to do
		if (!has_pending) {
			return;  // Don't register new event, let simulation end
		}

		// Periodic flow classification (from FLIN)
		for (unsigned int channel_id = 0; channel_id < channel_count; channel_id++)
		{
			for (unsigned int chip_id = 0; chip_id < chip_no_per_channel; chip_id++)
			{
				for (unsigned int pclass_id = 0; pclass_id < no_of_priority_classes; pclass_id++)
				{
					if (stream_count_per_priority_class[pclass_id] < 2)
						continue;
						
					low_intensity_class_read[channel_id][chip_id][pclass_id].clear();
					low_intensity_class_write[channel_id][chip_id][pclass_id].clear();
					head_high_read[channel_id][chip_id][pclass_id] = UserReadTRQueue[channel_id][chip_id][pclass_id].end();
					head_high_write[channel_id][chip_id][pclass_id] = UserWriteTRQueue[channel_id][chip_id][pclass_id].end();
					
					for (stream_id_type stream_cntr = 0; stream_cntr < stream_count_per_priority_class[pclass_id]; stream_cntr++)
					{
						// FLIN-style intensity classification
						if (flow_activity_info[channel_id][chip_id][pclass_id][stream_ids_per_priority_class[pclass_id][stream_cntr]].Serviced_read_requests_recent < alpha_read_for_epoch)
							low_intensity_class_read[channel_id][chip_id][pclass_id].insert(stream_ids_per_priority_class[pclass_id][stream_cntr]);
						if (flow_activity_info[channel_id][chip_id][pclass_id][stream_ids_per_priority_class[pclass_id][stream_cntr]].Serviced_write_requests_recent < alpha_write_for_epoch)
							low_intensity_class_write[channel_id][chip_id][pclass_id].insert(stream_ids_per_priority_class[pclass_id][stream_cntr]);
						
						// Update history
						flow_activity_info[channel_id][chip_id][pclass_id][stream_ids_per_priority_class[pclass_id][stream_cntr]].Serviced_read_requests_history += 
							flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_read_requests_recent;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_ids_per_priority_class[pclass_id][stream_cntr]].Serviced_read_requests_recent = 0;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_ids_per_priority_class[pclass_id][stream_cntr]].Serviced_write_requests_history += 
							flow_activity_info[channel_id][chip_id][pclass_id][stream_cntr].Serviced_write_requests_recent;
						flow_activity_info[channel_id][chip_id][pclass_id][stream_ids_per_priority_class[pclass_id][stream_cntr]].Serviced_write_requests_recent = 0;
					}
				}
			}
		}
		
		// Classify hot/cold flows based on write frequency
		classify_hot_cold_flows();
		
		Simulator->Register_sim_event(Simulator->Time() + flow_classification_epoch, this, 0, 0);
	}

	void TSU_WearAware::Prepare_for_transaction_submit()
	{
		opened_scheduling_reqs++;
		if (opened_scheduling_reqs > 1)
			return;
		transaction_receive_slots.clear();
	}

	void TSU_WearAware::Submit_transaction(NVM_Transaction_Flash* transaction)
	{
		transaction_receive_slots.push_back(transaction);
	}

	void TSU_WearAware::Schedule()
	{
		opened_scheduling_reqs--;
		if (opened_scheduling_reqs > 0)
			return;
		if (opened_scheduling_reqs < 0)
			PRINT_ERROR("TSU_WearAware Schedule function is invoked in an incorrect way!");

		if (transaction_receive_slots.size() == 0)
			return;

		for (std::list<NVM_Transaction_Flash*>::iterator it = transaction_receive_slots.begin();
			it != transaction_receive_slots.end(); it++)
		{
			flash_channel_ID_type channel_id = (*it)->Address.ChannelID;
			flash_chip_ID_type chip_id = (*it)->Address.ChipID;
			// Use Priority_class directly from transaction (same as TSU_Priority_OutOfOrder)
			unsigned int priority_class = static_cast<unsigned int>((*it)->Priority_class);
			if (priority_class >= no_of_priority_classes)
				priority_class = 0;
			stream_id_type stream_id = (*it)->Stream_id;
			
			switch ((*it)->Type)
			{
			case Transaction_Type::READ:
				switch ((*it)->Source)
				{
				case Transaction_Source_Type::CACHE:
				case Transaction_Source_Type::USERIO:
					if (stream_count_per_priority_class[priority_class] < 2)
					{
						UserReadTRQueue[channel_id][chip_id][priority_class].push_back(*it);
						continue;
					}
					flow_activity_info[channel_id][chip_id][priority_class][stream_id].Serviced_read_requests_recent++;
					flow_activity_info[channel_id][chip_id][priority_class][stream_id].Serviced_read_requests_total++;
					
					if (low_intensity_class_read[channel_id][chip_id][priority_class].find(stream_id) == low_intensity_class_read[channel_id][chip_id][priority_class].end())
					{
						UserReadTRQueue[channel_id][chip_id][priority_class].push_back(*it);
						auto tail = UserReadTRQueue[channel_id][chip_id][priority_class].end();
						tail--;
						estimate_alone_waiting_time(&UserReadTRQueue[channel_id][chip_id][priority_class], tail);
						stream_id_type flow_with_max_average_slowdown;
						double f = fairness_based_on_average_slowdown(channel_id, chip_id, priority_class, true, flow_with_max_average_slowdown);
						if (f < F_thr && stream_id == flow_with_max_average_slowdown)
							move_forward(&UserReadTRQueue[channel_id][chip_id][priority_class],
								tail,
								head_high_read[channel_id][chip_id][priority_class]);
						else 
							reorder_for_fairness(&UserReadTRQueue[channel_id][chip_id][priority_class],
								UserReadTRQueue[channel_id][chip_id][priority_class].begin(),
								head_high_read[channel_id][chip_id][priority_class]);
					}
					else
					{
						UserReadTRQueue[channel_id][chip_id][priority_class].insert(head_high_read[channel_id][chip_id][priority_class], *it);
						auto tail_low = head_high_read[channel_id][chip_id][priority_class];
						tail_low--;
						estimate_alone_waiting_time(&UserReadTRQueue[channel_id][chip_id][priority_class], tail_low);
						reorder_for_fairness(&UserReadTRQueue[channel_id][chip_id][priority_class],
							UserReadTRQueue[channel_id][chip_id][priority_class].begin(), tail_low);
					}
					break;
				case Transaction_Source_Type::MAPPING:
					MappingReadTRQueue[channel_id][chip_id].push_back(*it);
					break;
				case Transaction_Source_Type::GC_WL:
					GCReadTRQueue[channel_id][chip_id].push_back(*it);
					break;
				default:
					PRINT_ERROR("TSU_WearAware: Unhandled source type for read transaction!")
				}
				break;
				
			case Transaction_Type::WRITE:
				// Simulate write for wear tracking (like original simulator)
				simulate_write_operation(*it);
				
				switch ((*it)->Source)
				{
				case Transaction_Source_Type::CACHE:
				case Transaction_Source_Type::USERIO:
					if (stream_count_per_priority_class[priority_class] < 2)
					{
						UserWriteTRQueue[channel_id][chip_id][priority_class].push_back(*it);
						continue;
					}
					
					// Update wear-aware statistics
					update_flow_wear_stats(stream_id, channel_id, chip_id, priority_class, true);
					
					flow_activity_info[channel_id][chip_id][priority_class][stream_id].Serviced_write_requests_recent++;
					flow_activity_info[channel_id][chip_id][priority_class][stream_id].Serviced_write_requests_total++;
					
					if (low_intensity_class_write[channel_id][chip_id][priority_class].find(stream_id) == low_intensity_class_write[channel_id][chip_id][priority_class].end())
					{
						UserWriteTRQueue[channel_id][chip_id][priority_class].push_back(*it);
						auto tail = UserWriteTRQueue[channel_id][chip_id][priority_class].end();
						tail--;
						estimate_alone_waiting_time(&UserWriteTRQueue[channel_id][chip_id][priority_class], tail);
						stream_id_type flow_with_max_average_slowdown;
						double f = fairness_based_on_average_slowdown(channel_id, chip_id, priority_class, false, flow_with_max_average_slowdown);
						
						// Wear-aware modification: apply wear_bias multiplier to fairness score
						// Thesis formula: score = slowdown_factor × read_boost × wear_bias
						double wear_multiplier = compute_wear_bias_multiplier(*it);
						double combined_f = f * wear_multiplier;
						
						if (combined_f < F_thr && stream_id == flow_with_max_average_slowdown)
							move_forward(&UserWriteTRQueue[channel_id][chip_id][priority_class],
								tail,
								head_high_write[channel_id][chip_id][priority_class]);
						else 
							reorder_for_fairness(&UserWriteTRQueue[channel_id][chip_id][priority_class],
								UserWriteTRQueue[channel_id][chip_id][priority_class].begin(),
								head_high_write[channel_id][chip_id][priority_class]);
					}
					else
					{
						UserWriteTRQueue[channel_id][chip_id][priority_class].insert(head_high_write[channel_id][chip_id][priority_class], *it);
						auto tail_low = head_high_write[channel_id][chip_id][priority_class];
						tail_low--;
						estimate_alone_waiting_time(&UserWriteTRQueue[channel_id][chip_id][priority_class], tail_low);
						reorder_for_fairness(&UserWriteTRQueue[channel_id][chip_id][priority_class],
							UserWriteTRQueue[channel_id][chip_id][priority_class].begin(), tail_low);
					}
					break;
				case Transaction_Source_Type::MAPPING:
					MappingWriteTRQueue[channel_id][chip_id].push_back(*it);
					break;
				case Transaction_Source_Type::GC_WL:
					GCWriteTRQueue[channel_id][chip_id].push_back(*it);
					break;
				default:
					PRINT_ERROR("TSU_WearAware: Unhandled source type for write transaction!")
				}
				break;
				
			case Transaction_Type::ERASE:
				GCEraseTRQueue[channel_id][chip_id].push_back(*it);
				// Track erase for wear monitoring
				total_erase_count_++;
				break;
			default:
				break;
			}
		}

		// Dispatch transactions to chips
		for (flash_channel_ID_type channel_id = 0; channel_id < channel_count; channel_id++)
		{
			if (_NVMController->Get_channel_status(channel_id) == BusChannelStatus::IDLE)
			{
				for (unsigned int i = 0; i < chip_no_per_channel; i++) {
					NVM::FlashMemory::Flash_Chip* chip = _NVMController->Get_chip(channel_id, Round_robin_turn_of_channel[channel_id]);
					if (!service_read_transaction(chip))
						if (!service_write_transaction(chip))
							service_erase_transaction(chip);
					Round_robin_turn_of_channel[channel_id] = (flash_chip_ID_type)(Round_robin_turn_of_channel[channel_id] + 1) % chip_no_per_channel;
					if (_NVMController->Get_channel_status(chip->ChannelID) != BusChannelStatus::IDLE)
						break;
				}
			}
		}
	}

	// Wear-aware methods implementation
	
	double TSU_WearAware::compute_wear_bias_multiplier(NVM_Transaction_Flash* transaction)
	{
		// Compute wear_bias multiplier for the thesis formula:
		// score = slowdown_factor × read_boost × wear_bias
		// 
		// Effect: Low-wear target → Higher multiplier → Higher score → Gets priority
		//         High-wear target → Lower multiplier → Lower score → Lower priority
		//
		// This spreads wear by prioritizing writes to low-wear blocks
		
		stream_id_type stream_id = transaction->Stream_id;
		flash_channel_ID_type channel_id = transaction->Address.ChannelID;
		flash_chip_ID_type chip_id = transaction->Address.ChipID;
		
		// Get flow's wear contribution (normalized 0-1, higher = more worn)
		double flow_wear_level = 0.0;
		for (unsigned int pclass = 0; pclass < no_of_priority_classes; pclass++)
		{
			if (stream_id < max_flow_id_)
			{
				auto& flow_info = flow_activity_info[channel_id][chip_id][pclass][stream_id];
				if (flow_info.is_hot_flow)
				{
					flow_wear_level = 1.0;  // Hot flow = high wear
				}
			}
		}
		
		// wear_bias multiplier: 
		// - Low wear (flow_wear_level=0) → multiplier = 1 + wear_bias_ (boost score)
		// - High wear (flow_wear_level=1) → multiplier = 1 - wear_bias_ (reduce score)
		double multiplier = 1.0 + wear_bias_ * (1.0 - 2.0 * flow_wear_level);
		
		// Clamp to reasonable range [0.5, 1.5]
		return std::max(0.5, std::min(1.5, multiplier));
	}

	void TSU_WearAware::update_flow_wear_stats(stream_id_type stream_id, unsigned int channel_id, 
		unsigned int chip_id, unsigned int priority_class, bool is_write)
	{
		if (stream_id >= max_flow_id_) return;
		
		auto& flow_info = flow_activity_info[channel_id][chip_id][priority_class][stream_id];
		
		if (is_write)
		{
			flow_info.total_writes++;
			
			// Update write frequency using EWMA
			double current_time = static_cast<double>(Simulator->Time());
			if (flow_info.last_write_ts > 0)
			{
				double interval = current_time - flow_info.last_write_ts;
				if (interval > 0)
				{
					double instant_freq = 1.0 / interval;
					const double alpha = 0.1;  // EWMA smoothing factor
					flow_info.avg_write_freq = (1.0 - alpha) * flow_info.avg_write_freq + alpha * instant_freq;
				}
			}
			flow_info.last_write_ts = current_time;
		}
	}

	void TSU_WearAware::classify_hot_cold_flows()
	{
		// Classify flows as hot or cold based on their write frequency
		for (unsigned int channel_id = 0; channel_id < channel_count; channel_id++)
		{
			for (unsigned int chip_id = 0; chip_id < chip_no_per_channel; chip_id++)
			{
				for (unsigned int pclass_id = 0; pclass_id < no_of_priority_classes; pclass_id++)
				{
					for (stream_id_type stream_id = 0; stream_id < max_flow_id_; stream_id++)
					{
						auto& flow_info = flow_activity_info[channel_id][chip_id][pclass_id][stream_id];
						flow_info.is_hot_flow = (flow_info.avg_write_freq > hot_cold_threshold_);
					}
				}
			}
		}
	}

	double TSU_WearAware::get_combined_priority(NVM_Transaction_Flash* transaction, double slowdown_score)
	{
		// Thesis formula: score = slowdown_factor × read_boost × wear_bias
		// We multiply slowdown_score by wear_bias multiplier
		double wear_multiplier = compute_wear_bias_multiplier(transaction);
		
		// Low-wear target → higher multiplier → higher score → gets priority
		return slowdown_score * wear_multiplier;
	}

	// FLIN-style methods (same as TSU_FLIN)

	void TSU_WearAware::reorder_for_fairness(Flash_Transaction_Queue* queue, 
		std::list<NVM_Transaction_Flash*>::iterator start, 
		std::list<NVM_Transaction_Flash*>::iterator end)
	{
		if (queue->size() == 0) return;
		// Safety check: if end is queue->end() or start == end, nothing to reorder
		if (end == queue->end() || start == end) return;
		// Safety check: if queue is too small for reordering
		if (queue->size() < 2) return;
		
		std::list<NVM_Transaction_Flash*>::iterator itr = queue->begin();
		sim_time_type time_to_finish = 0;
		if(_NVMController->Is_chip_busy(*itr))
			if (_NVMController->Expected_finish_time(*itr) > Simulator->Time())
				time_to_finish = _NVMController->Expected_finish_time(*itr) - Simulator->Time();

		std::vector<sim_time_type> T_wait_shared_list;
		while (itr != start && itr != queue->end())
		{
			time_to_finish += _NVMController->Expected_transfer_time(*itr) + _NVMController->Expected_finish_time(*itr);
			itr++;
		}

		std::stack<double> min_slowdown_list, max_slowdown_list;
		double slowdown_min = 10000000000000000000.0, slowdown_max = 0;
		while (itr != std::next(end))
		{
			min_slowdown_list.push(slowdown_min);
			max_slowdown_list.push(slowdown_max);

			time_to_finish += _NVMController->Expected_transfer_time(*itr) + _NVMController->Expected_finish_time(*itr);
			sim_time_type T_TR_shared = time_to_finish + (Simulator->Time() - (*itr)->Issue_time);
			T_wait_shared_list.push_back(T_TR_shared);
			double slowdown = 1.0;
			if ((*itr)->Estimated_alone_waiting_time > 0)
				slowdown = (double)T_TR_shared / (double)(*itr)->Estimated_alone_waiting_time;
			if (slowdown < slowdown_min)
				slowdown_min = slowdown;
			if (slowdown > slowdown_max)
				slowdown_max = slowdown;
			itr++;
		}
		double fairness_max = (slowdown_max > 0) ? slowdown_min / slowdown_max : 1.0;

		sim_time_type T_new_alone = (*end)->Estimated_alone_waiting_time;
		if (T_new_alone == 0) T_new_alone = 1;
		sim_time_type T_new_shared_before = time_to_finish;

		auto final_position = end;
		auto traverser = end;
		time_to_finish -= _NVMController->Expected_transfer_time(*end) + _NVMController->Expected_finish_time(*end);
		double slowdown_min_reverse = 10000000000000000000.0, slowdown_max_reverse = 0;

		// Safety: avoid std::prev(begin()) which is undefined behavior
		while (traverser != start && (*traverser)->Stream_id == (*end)->Stream_id)
		{
			sim_time_type T_pos_alone = (*traverser)->Estimated_alone_waiting_time;
			if (T_pos_alone == 0) T_pos_alone = 1;
			sim_time_type T_pos_shared_before = time_to_finish;
			double slowdown_pos_before = (double)T_pos_shared_before / T_pos_alone;

			sim_time_type T_pos_shared_after = time_to_finish + _NVMController->Expected_transfer_time(*end) + _NVMController->Expected_finish_time(*end);
			double slowdown_pos_after = (double)T_pos_shared_after / T_pos_alone;

			sim_time_type T_new_shared_after = time_to_finish - _NVMController->Expected_transfer_time(*traverser) + _NVMController->Expected_finish_time(*traverser);
			double slowdown_new_after = (double)T_new_shared_after / T_new_alone;

			if (!min_slowdown_list.empty() && !max_slowdown_list.empty()) {
				double slowdown_min_local = min_slowdown_list.top();
				min_slowdown_list.pop();
				double slowdown_max_local = max_slowdown_list.top();
				max_slowdown_list.pop();
				if (slowdown_pos_after > slowdown_max_local)
					slowdown_max_local = slowdown_pos_after;
				if (slowdown_pos_after < slowdown_min_local)
					slowdown_min_local = slowdown_pos_after;

				if (slowdown_pos_after > slowdown_max_reverse)
					slowdown_max_reverse = slowdown_pos_after;
				if (slowdown_pos_after < slowdown_min_reverse)
					slowdown_min_reverse = slowdown_pos_after;
				
				if (slowdown_new_after > slowdown_max_reverse)
					slowdown_max_reverse = slowdown_new_after;
				if (slowdown_new_after < slowdown_min_reverse)
					slowdown_min_reverse = slowdown_new_after;

				double fairness_after = (slowdown_max_local > 0) ? slowdown_min_local / slowdown_max_local : 1.0;
				if (fairness_after > fairness_max)
				{
					fairness_max = fairness_after;
					final_position = traverser;
				}
			}

			time_to_finish -= _NVMController->Expected_transfer_time(*traverser) + _NVMController->Expected_finish_time(*traverser);
			traverser--;
		}

		if (final_position != end)
		{
			NVM_Transaction_Flash* tr = *end;
			queue->remove(end);
			queue->insert(final_position, tr);
		}
	}

	void TSU_WearAware::estimate_alone_waiting_time(Flash_Transaction_Queue* queue, 
		std::list<NVM_Transaction_Flash*>::iterator position)
	{
		if (queue->size() == 0) return;
		
		auto itr = position;
		if (itr != queue->begin())
			itr--;
		while (itr != queue->begin())
		{
			if ((*itr)->Stream_id == (*position)->Stream_id)
				break;
			itr--;
		}
		
		if (itr == queue->begin() && (*itr)->Stream_id != (*position)->Stream_id)
		{
			NVM_Transaction_Flash* chip_tr = _NVMController->Is_chip_busy_with_stream(*position);
			if (chip_tr == NULL)
				(*position)->Estimated_alone_waiting_time = 1;
			else
			{
				sim_time_type expected_last_time = chip_tr->Issue_time + chip_tr->Estimated_alone_waiting_time
					+ _NVMController->Expected_transfer_time(*position) + _NVMController->Expected_finish_time(*position);

				if (expected_last_time > Simulator->Time())
					(*position)->Estimated_alone_waiting_time = expected_last_time - Simulator->Time();
				else
					(*position)->Estimated_alone_waiting_time = 1;
				
				return;
			}
		}
		
		sim_time_type expected_last_time = (*itr)->Issue_time + (*itr)->Estimated_alone_waiting_time
			+ _NVMController->Expected_transfer_time(*position) + _NVMController->Expected_finish_time(*position);

		if (expected_last_time > Simulator->Time())
			(*position)->Estimated_alone_waiting_time = expected_last_time - Simulator->Time();
		else
			(*position)->Estimated_alone_waiting_time = 1;
	}

	double TSU_WearAware::fairness_based_on_average_slowdown(unsigned int channel_id, unsigned int chip_id, 
		unsigned int priority_class, bool is_read, stream_id_type& flow_with_max_average_slowdown)
	{
		double slowdown_max = 0, slowdown_min = 10000000000000000000.0;
		flow_with_max_average_slowdown = 0;
		
		if (is_read)
		{
			for (unsigned int i = 0; i < stream_count_per_priority_class[priority_class]; i++)
			{
				double average_slowdown = flow_activity_info[channel_id][chip_id][priority_class][stream_ids_per_priority_class[priority_class][i]].Sum_read_slowdown;
				if (average_slowdown > slowdown_max) {
					slowdown_max = average_slowdown;
					flow_with_max_average_slowdown = stream_ids_per_priority_class[priority_class][i];
				}
				if (average_slowdown < slowdown_min)
					slowdown_min = average_slowdown;
			}
		}
		else
		{
			for (unsigned int i = 0; i < stream_count_per_priority_class[priority_class]; i++)
			{
				double average_slowdown = flow_activity_info[channel_id][chip_id][priority_class][stream_ids_per_priority_class[priority_class][i]].Sum_write_slowdown;
				
				// Wear-aware modification: adjust slowdown based on flow's wear contribution
				if (wear_bias_ > 0)
				{
					auto& flow_info = flow_activity_info[channel_id][chip_id][priority_class][stream_ids_per_priority_class[priority_class][i]];
					if (flow_info.is_hot_flow)
					{
						// Penalize hot flows slightly to balance wear
						average_slowdown *= (1.0 + wear_bias_ * 0.2);
					}
				}
				
				if (average_slowdown > slowdown_max) {
					slowdown_max = average_slowdown;
					flow_with_max_average_slowdown = stream_ids_per_priority_class[priority_class][i];
				}
				if (average_slowdown < slowdown_min)
					slowdown_min = average_slowdown;
			}
		}

		return (slowdown_max > 0) ? slowdown_min / slowdown_max : 1.0;
	}

	void TSU_WearAware::move_forward(Flash_Transaction_Queue* queue, 
		std::list<NVM_Transaction_Flash*>::iterator TRnew_pos, 
		std::list<NVM_Transaction_Flash*>::iterator ultimate_posistion)
	{
		if (queue->size() <= 1) return;
		if (TRnew_pos == queue->begin()) return;
		
		auto Tnew_final_pos = TRnew_pos;
		Tnew_final_pos--;
		while (Tnew_final_pos != queue->begin() && 
			   (*Tnew_final_pos)->Stream_id != (*TRnew_pos)->Stream_id && 
			   !(*Tnew_final_pos)->FLIN_Barrier && 
			   Tnew_final_pos != ultimate_posistion)
			Tnew_final_pos--;

		if (Tnew_final_pos == ultimate_posistion 
			&& (*Tnew_final_pos)->Stream_id != (*ultimate_posistion)->Stream_id 
			&& !(*TRnew_pos)->FLIN_Barrier)
		{
			NVM_Transaction_Flash* tr = *TRnew_pos;
			queue->remove(TRnew_pos);
			queue->insert(Tnew_final_pos, tr);
			tr->FLIN_Barrier = true;
		}
		else if (Tnew_final_pos != queue->begin())
		{
			NVM_Transaction_Flash* tr = *TRnew_pos;
			queue->remove(TRnew_pos);
			Tnew_final_pos--;
			queue->insert(Tnew_final_pos, tr);
			tr->FLIN_Barrier = true;
		}
	}

	void TSU_WearAware::initialize_scheduling_turns()
	{
		unsigned int total_turns = (unsigned int)std::pow(2, no_of_priority_classes) - 1;
		if (total_turns == 0) total_turns = 1;
		
		for (unsigned int i = 0; i < total_turns; i++)
		{
			scheduling_turn_assignments_read.push_back(0);
			scheduling_turn_assignments_write.push_back(0);
		}

		unsigned int priority_class = 1;
	
		while (priority_class <= no_of_priority_classes)
		{
			unsigned int step = (unsigned int)std::pow(2, no_of_priority_classes);
			if (step == 0) step = 1;
			for (unsigned int i = (unsigned int)std::pow(2, no_of_priority_classes - 1); i < total_turns; i += step)
			{
				scheduling_turn_assignments_read[i] = priority_class - 1;
				scheduling_turn_assignments_write[i] = priority_class - 1;
			}
			priority_class++;
		}
		current_turn_read = 0;
		current_turn_write = 0;
	}

	bool TSU_WearAware::service_read_transaction(NVM::FlashMemory::Flash_Chip* chip)
	{
		// Check chip status first - if not idle, cannot issue command
		if (_NVMController->GetChipStatus(chip) != ChipStatus::IDLE)
			return false;

		Flash_Transaction_Queue *sourceQueue1 = NULL, *sourceQueue2 = NULL;

		if (MappingReadTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
		{
			sourceQueue1 = &MappingReadTRQueue[chip->ChannelID][chip->ChipID];
			if (ftl->GC_and_WL_Unit->GC_is_in_urgent_mode(chip) && GCReadTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
				sourceQueue2 = &GCReadTRQueue[chip->ChannelID][chip->ChipID];
			else
			{
				for (unsigned int i = 0; i < no_of_priority_classes; i++)
				{
					if (UserReadTRQueue[chip->ChannelID][chip->ChipID][i].size() > 0) {
						sourceQueue2 = &UserReadTRQueue[chip->ChannelID][chip->ChipID][i];
						break;
					}
				}
			}
			return issue_command_to_chip(sourceQueue1, sourceQueue2, Transaction_Type::READ, false);
		}

		if (ftl->GC_and_WL_Unit->GC_is_in_urgent_mode(chip))
		{
			if (GCReadTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
			{
				sourceQueue1 = &GCReadTRQueue[chip->ChannelID][chip->ChipID];
				return issue_command_to_chip(sourceQueue1, NULL, Transaction_Type::READ, false);
			}
		}

		for (unsigned int i = 0; i < no_of_priority_classes; i++)
		{
			if (UserReadTRQueue[chip->ChannelID][chip->ChipID][i].size() > 0)
			{
				sourceQueue1 = &UserReadTRQueue[chip->ChannelID][chip->ChipID][i];
				if (GCReadTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
					sourceQueue2 = &GCReadTRQueue[chip->ChannelID][chip->ChipID];
				return issue_command_to_chip(sourceQueue1, sourceQueue2, Transaction_Type::READ, false);
			}
		}

		return false;
	}

	bool TSU_WearAware::service_write_transaction(NVM::FlashMemory::Flash_Chip* chip)
	{
		// Check chip status first - if not idle, cannot issue command
		if (_NVMController->GetChipStatus(chip) != ChipStatus::IDLE)
			return false;

		Flash_Transaction_Queue *sourceQueue1 = NULL, *sourceQueue2 = NULL;

		if (MappingWriteTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
		{
			sourceQueue1 = &MappingWriteTRQueue[chip->ChannelID][chip->ChipID];
			if (ftl->GC_and_WL_Unit->GC_is_in_urgent_mode(chip) && GCWriteTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
				sourceQueue2 = &GCWriteTRQueue[chip->ChannelID][chip->ChipID];
			else
			{
				for (unsigned int i = 0; i < no_of_priority_classes; i++)
				{
					if (UserWriteTRQueue[chip->ChannelID][chip->ChipID][i].size() > 0) {
						sourceQueue2 = &UserWriteTRQueue[chip->ChannelID][chip->ChipID][i];
						break;
					}
				}
			}
			return issue_command_to_chip(sourceQueue1, sourceQueue2, Transaction_Type::WRITE, false);
		}

		if (ftl->GC_and_WL_Unit->GC_is_in_urgent_mode(chip))
		{
			if (GCWriteTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
			{
				sourceQueue1 = &GCWriteTRQueue[chip->ChannelID][chip->ChipID];
				return issue_command_to_chip(sourceQueue1, NULL, Transaction_Type::WRITE, false);
			}
		}

		for (unsigned int i = 0; i < no_of_priority_classes; i++)
		{
			if (UserWriteTRQueue[chip->ChannelID][chip->ChipID][i].size() > 0)
			{
				sourceQueue1 = &UserWriteTRQueue[chip->ChannelID][chip->ChipID][i];
				if (GCWriteTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
					sourceQueue2 = &GCWriteTRQueue[chip->ChannelID][chip->ChipID];
				return issue_command_to_chip(sourceQueue1, sourceQueue2, Transaction_Type::WRITE, false);
			}
		}

		return false;
	}

	bool TSU_WearAware::service_erase_transaction(NVM::FlashMemory::Flash_Chip* chip)
	{
		if (_NVMController->GetChipStatus(chip) != ChipStatus::IDLE)
			return false;

		if (GCEraseTRQueue[chip->ChannelID][chip->ChipID].size() > 0)
			return issue_command_to_chip(&GCEraseTRQueue[chip->ChannelID][chip->ChipID], NULL, Transaction_Type::ERASE, false);
		return false;
	}

	// Wear statistics methods
	
	double TSU_WearAware::Get_wear_variance() const
	{
		if (total_erase_count_ == 0) return 0.0;
		
		// Calculate mean erase count
		double sum = 0.0;
		uint64_t block_count = 0;
		for (unsigned int ch = 0; ch < channel_count; ch++) {
			for (unsigned int chip = 0; chip < chip_no_per_channel; chip++) {
				for (uint32_t blk = 0; blk < blocks_per_chip_; blk++) {
					sum += block_wear_info_[ch][chip][blk].erase_count;
					block_count++;
				}
			}
		}
		
		if (block_count == 0) return 0.0;
		double mean = sum / block_count;
		if (mean == 0.0) return 0.0;
		
		// Calculate variance
		double variance = 0.0;
		for (unsigned int ch = 0; ch < channel_count; ch++) {
			for (unsigned int chip = 0; chip < chip_no_per_channel; chip++) {
				for (uint32_t blk = 0; blk < blocks_per_chip_; blk++) {
					double diff = block_wear_info_[ch][chip][blk].erase_count - mean;
					variance += diff * diff;
				}
			}
		}
		variance /= block_count;
		
		// Return CV (coefficient of variation)
		double stddev = std::sqrt(variance);
		return stddev / mean;
	}

	double TSU_WearAware::Get_max_erase_count() const
	{
		return static_cast<double>(max_erase_count_);
	}

	double TSU_WearAware::Get_min_erase_count() const
	{
		return (min_erase_count_ == UINT64_MAX) ? 0.0 : static_cast<double>(min_erase_count_);
	}

	double TSU_WearAware::Get_avg_erase_count() const
	{
		if (channel_count == 0 || chip_no_per_channel == 0) return 0.0;
		return static_cast<double>(total_erase_count_) / (channel_count * chip_no_per_channel);
	}

	void TSU_WearAware::Report_results_in_XML(std::string name_prefix, Utils::XmlWriter& xmlwriter) 
	{
		// Calculate wear distribution metrics
		double wear_cv = Get_wear_variance();
		double max_ec = Get_max_erase_count();
		double min_ec = Get_min_erase_count();
		double avg_ec = Get_avg_erase_count();
		double spread = max_ec - min_ec;
		
		xmlwriter.Write_open_tag(name_prefix + ".TSU_WearAware");
		xmlwriter.Write_attribute_string("Type", "WEAR_AWARE");
		xmlwriter.Write_attribute_string("Wear_Bias", std::to_string(wear_bias_));
		xmlwriter.Write_attribute_string("Hot_Cold_Threshold", std::to_string(hot_cold_threshold_));
		xmlwriter.Write_attribute_string("Total_Erase_Count", std::to_string(total_erase_count_));
		xmlwriter.Write_attribute_string("Max_Erase_Count", std::to_string(static_cast<uint64_t>(max_ec)));
		xmlwriter.Write_attribute_string("Min_Erase_Count", std::to_string(static_cast<uint64_t>(min_ec)));
		xmlwriter.Write_attribute_string("Avg_Erase_Count", std::to_string(avg_ec));
		xmlwriter.Write_attribute_string("Erase_Count_Spread", std::to_string(static_cast<uint64_t>(spread)));
		xmlwriter.Write_attribute_string("Wear_Distribution_CV", std::to_string(wear_cv));
		xmlwriter.Write_close_tag();
	}
	
	// ================= Simulated Wear Operations (like original simulator) =================
	
	void TSU_WearAware::simulate_write_operation(NVM_Transaction_Flash* transaction)
	{
		if (transaction->Type != Transaction_Type::WRITE) return;
		
		// Get physical location
		unsigned int channel_id = transaction->Address.ChannelID;
		unsigned int chip_id = transaction->Address.ChipID;
		
		// Get LBA for hot/cold classification
		uint64_t lba = transaction->LPA;  // Use LPA as proxy for LBA
		
		// Update LBA write frequency (EWMA)
		double current_time = static_cast<double>(Simulator->Time()) / 1e9;  // Convert to seconds
		auto& lba_stats = lba_write_stats_[lba];
		
		double time_diff = current_time - lba_stats.last_write_time;
		if (time_diff <= 0) time_diff = 0.001;
		
		double instant_freq = 1.0 / time_diff;
		if (lba_stats.write_count == 0) {
			lba_stats.ewma_frequency = instant_freq;
		} else {
			lba_stats.ewma_frequency = ewma_alpha_ * instant_freq + (1.0 - ewma_alpha_) * lba_stats.ewma_frequency;
		}
		lba_stats.write_count++;
		lba_stats.last_write_time = current_time;
		
		// Determine if this is hot data
		bool is_hot = is_hot_lba(lba);
		
		// Allocate block and write page (wear-aware)
		uint32_t block_id = allocate_block_for_write(channel_id, chip_id, is_hot);
		
		if (block_id < blocks_per_chip_) {
			auto& block = block_wear_info_[channel_id][chip_id][block_id];
			block.valid_pages++;
			
			// Simulate block full -> erase
			if (block.valid_pages >= pages_per_block_) {
				simulate_block_erase(channel_id, chip_id, block_id);
			}
		}
	}
	
	bool TSU_WearAware::is_hot_lba(uint64_t lba) const
	{
		auto it = lba_write_stats_.find(lba);
		if (it == lba_write_stats_.end()) return false;
		
		// Require at least 3 writes before classifying as hot
		if (it->second.write_count < 3) return false;
		
		// Hot if frequency exceeds threshold
		return it->second.ewma_frequency > hot_cold_threshold_;
	}
	
	uint32_t TSU_WearAware::allocate_block_for_write(unsigned int channel_id, unsigned int chip_id, bool for_hot_data)
	{
		if (channel_id >= block_wear_info_.size() || chip_id >= block_wear_info_[channel_id].size()) {
			return 0;
		}
		
		uint32_t best_block = 0;
		
		if (for_hot_data) {
			// HOT DATA: prefer high-wear blocks (concentrate wear)
			uint64_t max_erase = 0;
			for (uint32_t blk = 0; blk < blocks_per_chip_; blk++) {
				auto& block = block_wear_info_[channel_id][chip_id][blk];
				if (block.valid_pages < pages_per_block_ && block.erase_count >= max_erase) {
					max_erase = block.erase_count;
					best_block = blk;
				}
			}
		} else {
			// COLD DATA: prefer low-wear blocks (spread wear)
			uint64_t min_erase = UINT64_MAX;
			for (uint32_t blk = 0; blk < blocks_per_chip_; blk++) {
				auto& block = block_wear_info_[channel_id][chip_id][blk];
				if (block.valid_pages < pages_per_block_ && block.erase_count < min_erase) {
					min_erase = block.erase_count;
					best_block = blk;
				}
			}
		}
		
		return best_block;
	}
	
	void TSU_WearAware::simulate_block_erase(unsigned int channel_id, unsigned int chip_id, uint32_t block_id)
	{
		if (channel_id >= block_wear_info_.size() || 
		    chip_id >= block_wear_info_[channel_id].size() ||
		    block_id >= block_wear_info_[channel_id][chip_id].size()) {
			return;
		}
		
		auto& block = block_wear_info_[channel_id][chip_id][block_id];
		block.erase_count++;
		block.valid_pages = 0;
		block.invalid_pages = 0;
		
		// Update global stats
		total_erase_count_++;
		if (block.erase_count > max_erase_count_) {
			max_erase_count_ = block.erase_count;
		}
		if (block.erase_count < min_erase_count_) {
			min_erase_count_ = block.erase_count;
		}
	}

}

