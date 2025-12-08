# MQSim Wear-Aware Extension

This document describes the wear-aware scheduling and block management extensions implemented in MQSim for the SSD Fairness project.

---

## Table of Contents

1. [Overview](#overview)
2. [Architecture](#architecture)
3. [Key Modifications](#key-modifications)
4. [Configuration](#configuration)
5. [Building](#building)
6. [Running Experiments](#running-experiments)
7. [Trace Conversion](#trace-conversion)
8. [Experimental Results](#experimental-results)
9. [File Reference](#file-reference)

---

## Overview

The Wear-Aware extension adds intelligent wear leveling capabilities to MQSim by implementing:

1. **Hot/Cold Data Classification**: Tracks write frequency per logical page address (LPA) using Exponentially Weighted Moving Average (EWMA)
2. **Wear-Aware Block Allocation**: Routes hot data to high-wear blocks and cold data to low-wear blocks
3. **Wear-Aware Garbage Collection**: Prioritizes blocks with high invalid page counts and low erase counts
4. **TSU-Level Wear Biasing**: Incorporates wear scores into transaction scheduling decisions

### Design Philosophy

The core strategy is based on the observation that:
- **Hot data** (frequently overwritten) will soon be invalidated, so placing it on already-worn blocks concentrates wear on blocks that will be reclaimed soon
- **Cold data** (rarely modified) persists longer, so placing it on fresh blocks spreads usage across the flash array

Combined with wear-aware GC that preferentially erases less-worn blocks, this approach naturally balances wear across all blocks over time.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         Host Interface                          │
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Transaction Scheduling Unit                   │
│  ┌─────────────────────────────────────────────────────────────┐│
│  │  TSU_WearAware: Extends TSU_FLIN with wear-biased scoring  ││
│  │  - Tracks per-flow write frequency                          ││
│  │  - Computes wear_score for scheduling decisions             ││
│  └─────────────────────────────────────────────────────────────┘│
└─────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Flash Translation Layer                       │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  Address_Mapping_Unit_Page_Level                          │  │
│  │  - EWMA-based LPA write frequency tracking                │  │
│  │  - Hot/cold classification per LPA                        │  │
│  └───────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  Flash_Block_Manager_WearAware                            │  │
│  │  - Wear-aware block allocation                            │  │
│  │  - Hot data → high erase count blocks                     │  │
│  │  - Cold data → low erase count blocks                     │  │
│  └───────────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │  GC_and_WL_Unit_Page_Level (WEAR_AWARE policy)            │  │
│  │  - Prioritizes: max invalid pages + min erase count       │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Key Modifications

### 1. Hot/Cold Data Classification (`Address_Mapping_Unit_Page_Level`)

```cpp
// Per-LPA write statistics
struct LPA_Write_Stats {
    uint64_t write_count;
    double ewma_frequency;
    sim_time_type last_write_time;
};

// EWMA update on each write
void record_lpa_write(LPA_type lpa, sim_time_type current_time) {
    double interval = (current_time - stats.last_write_time) / 1e9; // seconds
    double frequency = 1.0 / std::max(interval, 0.001);
    stats.ewma_frequency = ewma_alpha_ * frequency + (1 - ewma_alpha_) * stats.ewma_frequency;
    stats.write_count++;
}

// Classification
bool is_hot_lpa(LPA_type lpa) {
    return stats.write_count >= 2 && stats.ewma_frequency > hot_cold_threshold_;
}
```

### 2. Wear-Aware Block Allocation (`Flash_Block_Manager_WearAware`)

```cpp
Block_Pool_Slot_Type* Get_wear_aware_free_block(
    PlaneBookKeepingType* plane_record, 
    stream_id_type stream_id,
    bool for_mapping_data, 
    bool is_hot_data)
{
    if (is_hot_data) {
        // HOT DATA: Select block with HIGHEST erase count
        auto it = plane_record->Free_block_pool.rbegin();
        new_block = it->second;
        hot_block_allocations_++;
    } else {
        // COLD DATA: Select block with LOWEST erase count
        new_block = plane_record->Free_block_pool.begin()->second;
        cold_block_allocations_++;
    }
    return new_block;
}
```

### 3. Wear-Aware GC Policy (`GC_and_WL_Unit_Page_Level`)

```cpp
case GC_Block_Selection_Policy_Type::WEAR_AWARE:
{
    // Find block with: max invalid pages, then min erase count
    unsigned int max_invalid = 0;
    unsigned int min_erase_for_max_invalid = UINT_MAX;
    
    for (auto& block : blocks) {
        if (block.Invalid_page_count > max_invalid) {
            max_invalid = block.Invalid_page_count;
            min_erase_for_max_invalid = block.Erase_count;
            gc_candidate = block.BlockID;
        } else if (block.Invalid_page_count == max_invalid && 
                   block.Erase_count < min_erase_for_max_invalid) {
            min_erase_for_max_invalid = block.Erase_count;
            gc_candidate = block.BlockID;
        }
    }
    break;
}
```

### 4. Block Manager Statistics Reporting

Added `Report_results_in_XML()` to output wear statistics:

```xml
<SSDDevice.BlockManager>
    <Total_Block_Erases>35024</Total_Block_Erases>
    <Max_Block_Erase_Count>2</Max_Block_Erase_Count>
    <Min_Block_Erase_Count>0</Min_Block_Erase_Count>
    <Mean_Block_Erase_Count>0.85</Mean_Block_Erase_Count>
    <Erase_StdDev>0.42</Erase_StdDev>
    <Erase_CV_Percent>49.4</Erase_CV_Percent>
</SSDDevice.BlockManager>
```

---

## Configuration

### SSD Configuration (`ssdconfig.xml`)

Key parameters for wear-aware operation:

```xml
<!-- Transaction Scheduling Policy -->
<Transaction_Scheduling_Policy>WEAR_AWARE</Transaction_Scheduling_Policy>

<!-- GC Block Selection Policy -->
<GC_Block_Selection_Policy>WEAR_AWARE</GC_Block_Selection_Policy>

<!-- Force GC triggering -->
<GC_Exec_Threshold>0.05</GC_Exec_Threshold>
```

### Workload Configuration

For trace-based workloads, set high initial occupancy to trigger GC:

```xml
<IO_Flow_Parameter_Set_Trace_Based>
    <Initial_Occupancy_Percentage>98</Initial_Occupancy_Percentage>
    <Relay_Count>3</Relay_Count>
    <File_Path>traces/region1_tectonic.trace</File_Path>
</IO_Flow_Parameter_Set_Trace_Based>
```

---

## Building

### Windows (Visual Studio)

1. Open `MQSim.sln` in Visual Studio 2017 or later
2. Set Solution Configuration to **Release**
3. Build Solution (Ctrl+Shift+B)
4. Executable: `MQSim.exe`

### Linux

```bash
make clean
make
```

---

## Running Experiments

### Basic Usage

```bash
# Windows
.\MQSim.exe -i ssdconfig.xml -w workload.xml

# Linux
./MQSim -i ssdconfig.xml -w workload.xml
```

### Comparing FLIN vs WEAR_AWARE

Use the provided PowerShell script to run both configurations:

```powershell
# Run all 7 regions with both policies
.\run_7regions_gc.ps1
```

Or manually:

```powershell
# FLIN baseline
(Get-Content ssdconfig.xml) -replace 'WEAR_AWARE', 'FLIN' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>WEAR_AWARE', '<GC_Block_Selection_Policy>RGA' | Set-Content ssdconfig.xml
.\MQSim.exe -i ssdconfig.xml -w workload_r1.xml
Move-Item workload_r1_scenario_1.xml Results_FLIN_R1.xml

# WEAR_AWARE
(Get-Content ssdconfig.xml) -replace 'FLIN', 'WEAR_AWARE' | Set-Content ssdconfig.xml
(Get-Content ssdconfig.xml) -replace '<GC_Block_Selection_Policy>RGA', '<GC_Block_Selection_Policy>WEAR_AWARE' | Set-Content ssdconfig.xml
.\MQSim.exe -i ssdconfig.xml -w workload_r1.xml
Move-Item workload_r1_scenario_1.xml Results_WEAR_R1.xml
```

### Generating Comparison Charts

```bash
python plot_7regions_v3.py
```

Output: `thesis_final_chart.png`

---

## Trace Conversion

### Meta Tectonic Traces

Convert Tectonic traces to MQSim DiskSim format:

```bash
python convert_tectonic_trace.py
```

Input format:
```
# Tectonic trace format (space-separated)
timestamp block_id io_offset io_size op_type ...
```

Output format (DiskSim ASCII):
```
timestamp device_id start_sector sector_count type
```

### Azure Storage Traces

```bash
python convert_storage_trace.py
```

### Timestamp Compression

For denser workloads (to trigger more GC):

```bash
python compress_trace.py --factor 1000
```

---

## Experimental Results

### Test Environment

- **Traces**: Meta Tectonic storage traces (Regions 1-7)
- **SSD Config**: 8 channels, 4 chips/channel, 2 dies/chip, 2 planes/die
- **Initial Occupancy**: 98% (to force GC)
- **Baseline**: FLIN scheduler + RGA GC policy

### Results Summary (6 Regions with GC)

| Region | CV (FLIN) | CV (WEAR) | CV Improvement | Max Erase Improvement |
|--------|-----------|-----------|----------------|----------------------|
| Region 1 | 5.75 | 2.86 | **-50.2%** | **-71.4%** |
| Region 3 | 4.52 | 2.97 | **-34.3%** | **-75.0%** |
| Region 4 | 5.87 | 2.91 | **-50.4%** | **-83.3%** |
| Region 5 | 5.71 | 2.80 | **-51.0%** | **-71.4%** |
| Region 6 | 5.72 | 2.76 | **-51.7%** | **-66.7%** |
| Region 7 | 5.76 | 2.84 | **-50.7%** | **-71.4%** |
| **Average** | | | **-48.0%** | **-73.2%** |

### Key Findings

1. **Same Total Work**: Total block erases are identical between FLIN and WEAR_AWARE
2. **Better Distribution**: Wear CV reduced by ~48% on average
3. **Extended Lifetime**: Maximum block erase count reduced by ~73%
4. **No Performance Impact**: Slowdown fairness unchanged

---

## File Reference

### New Source Files

| File | Description |
|------|-------------|
| `src/ssd/TSU_WearAware.cpp/h` | Wear-aware transaction scheduling unit |
| `src/ssd/Flash_Block_Manager_WearAware.cpp/h` | Wear-aware block allocation |

### Modified Source Files

| File | Modification |
|------|--------------|
| `src/ssd/TSU_FLIN.cpp/h` | Bug fixes (iterator bounds, chip status checks) |
| `src/ssd/Address_Mapping_Unit_Page_Level.cpp/h` | Hot/cold LPA classification |
| `src/ssd/GC_and_WL_Unit_Page_Level.cpp` | WEAR_AWARE GC policy |
| `src/ssd/GC_and_WL_Unit_Base.h` | Added WEAR_AWARE enum |
| `src/ssd/Flash_Block_Manager_Base.cpp/h` | XML statistics reporting |
| `src/ssd/FTL.cpp` | Block manager stats integration |
| `src/exec/SSD_Device.cpp` | WearAware block manager instantiation |
| `src/exec/Device_Parameter_Set.cpp` | WEAR_AWARE config parsing |
| `src/main.cpp` | Removed blocking cin.get() |

### Utility Scripts

| Script | Purpose |
|--------|---------|
| `convert_tectonic_trace.py` | Convert Tectonic traces to DiskSim format |
| `convert_storage_trace.py` | Convert Azure storage traces |
| `compress_trace.py` | Compress trace timestamps |
| `plot_7regions_v3.py` | Generate comparison charts |
| `run_7regions_gc.ps1` | Automated batch testing |

### Configuration Files

| File | Purpose |
|------|---------|
| `ssdconfig.xml` | SSD device configuration |
| `workload_r[1-7].xml` | Region-specific workload definitions |

---

## References

1. Tavakkol et al., "MQSim: A Framework for Enabling Realistic Studies of Modern Multi-Queue SSD Devices", FAST 2018
2. Bjørling et al., "FLIN: Enabling Fairness and Enhancing Performance in Modern NVMe Solid State Drives", FAST 2021

---

## License

This extension is provided for educational and research purposes. The base MQSim simulator is subject to its original license terms.

