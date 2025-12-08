# SSD Fairness Simulator 
## By Haoxiong Zhang's Group
An educational C++17 simulator for experimenting with multi-tenant Solid-State Drive (SSD) schedulers. The simulator ingests trace files, feeds requests through pluggable scheduling policies, models a multi-channel SSD, and reports fairness/latency/wear metrics.



---

## Table of Contents

1. [Project Overview](#project-overview)  
2. [Repository Layout](#repository-layout)  
3. [Build & Run](#build--run)  
4. [Command-Line Interface](#command-line-interface)  
5. [Trace Format](#trace-format)  
6. [Scheduler Policies](#scheduler-policies)  
7. [Wear Leveling](#wear-leveling)  
8. [Metrics & Outputs](#metrics--outputs)  
9. [Real-World Traces](#real-world-traces)  
10. [Testing & Automation](#testing--automation)  
11. [Extending the Simulator](#extending-the-simulator)  
12. [MQSim Industrial Simulator Evaluation](#mqsim-industrial-simulator-evaluation)

---

## Project Overview

At a high level the simulator repeatedly:

1. Reads a CSV trace containing `(timestamp, process_id, op, address, size)` rows.  
2. Feeds requests into the selected scheduler policy.  
3. Dispatches requests onto the SSD model as channels become free.  
4. Records per-user metrics (latency, throughput) and Jain's fairness index.  
5. Tracks wear leveling statistics (erase counts, variance, estimated lifetime).
6. Optionally plots results using the helper scripts in `tools/`.

---

## Repository Layout

| Path | Description |
| ---- | ----------- |
| `src/` | Implementations for the main driver, SSD model, schedulers, metrics, and utilities. |
| `include/` | Public headers describing the simulator interfaces. |
| `traces/` | Sample traces and converted real-world traces. |
| `tools/` | Optional helpers (`trace_gen.py`, `plot_results.py`). |
| `scripts/` | Automation helpers and trace conversion scripts. |
| `test_data/` | Generated traces used by tests and the automation harness. |
| `tests/` | Lightweight C++ unit/integration tests built with CTest. |
| `docs/` | Documentation for algorithms, wear leveling, and scenarios. |
| `results/` | Output directory for simulation results. |
| `run.sh` | Convenience script that builds, runs a trace, and performs plotting. |

---

## Build & Run

### Prerequisites

- CMake ≥ 3.10  
- A C++17 compiler (GCC, Clang, MSVC)  
- Python 3 if you plan to generate traces or plot results  
- (Optional) pandas, matplotlib, seaborn for plotting

### Linux/macOS Build

```bash
mkdir -p build
cd build
cmake ..
make -j$(nproc)
```

### Windows Build (Visual Studio)

```powershell
mkdir build
cd build
cmake ..
cmake --build . --config Release
```

Or open `build/ssd-fairness.sln` in Visual Studio.

### Quick Test

```bash
# Linux/macOS
./build/ssd-fairness --trace traces/example.csv --scheduler rr

# Windows
.\build\Release\ssd-fairness.exe --trace traces\example.csv --scheduler rr
```

---

## Command-Line Interface

```
ssd-fairness [options]
```

### Basic Options

| Option | Description |
| ------ | ----------- |
| `-t, --trace PATH` | CSV trace to load (required). |
| `-s, --scheduler NAME` | Scheduler policy (see below). |
| `-o, --results PATH` | Output path for results CSV. |
| `-q, --quantum BYTES` | DRR quantum size (default: 8192). |
| `-u, --users N` | Override number of users. |
| `-W, --weights CSV` | Comma-separated per-user weights. |

### SSD Configuration

| Option | Description |
| ------ | ----------- |
| `-c, --channels N` | Number of SSD channels (default: 8). |
| `-r, --read-bw MBPS` | Aggregate read bandwidth (default: 2000 MB/s). |
| `-w, --write-bw MBPS` | Aggregate write bandwidth (default: 1200 MB/s). |

### Wear Leveling Options (for `wear` scheduler)

| Option | Description |
| ------ | ----------- |
| `--wear-blocks N` | Number of physical blocks (default: 1024). |
| `--wear-pe-cycles N` | Max P/E cycles per block (default: 3000). |
| `--wear-hot-threshold N` | Hot address write threshold (default: 10). |
| `--wear-bias F` | Wear bias factor 0.0-1.0 (default: 0.5). |

### Examples

```bash
# Round Robin scheduler
./ssd-fairness --trace traces/example.csv --scheduler rr

# Deficit Round Robin with custom quantum
./ssd-fairness --trace traces/example.csv --scheduler drr --quantum 16384

# Quick Fair Queuing with weights
./ssd-fairness --trace traces/example.csv --scheduler qfq --weights 1,2,1,1

# FLIN (Fairness-aware Latency Interference Normalizer)
./ssd-fairness --trace traces/example.csv --scheduler flin

# Wear-Aware Scheduler
./ssd-fairness --trace traces/example.csv --scheduler wear \
    --wear-blocks 1024 --wear-pe-cycles 3000 --wear-bias 0.5
```

---

## Trace Format

### Standard CSV Format

```csv
timestamp,process_id,user_id,type,address,size
0,proc1,0,READ,0x1000,4096
100,proc2,1,WRITE,0x2000,8192
```

| Column | Description |
| ------ | ----------- |
| `timestamp` | Arrival time in microseconds. |
| `process_id` | Arbitrary process identifier. |
| `user_id` | Integer tenant ID (0-based). |
| `type` | `READ` or `WRITE` (case-insensitive). |
| `address` | Logical block address (hex or decimal). |
| `size` | Request size in bytes. |

### Legacy 5-Column Format

```csv
timestamp,process_id,type,address,size
```

User IDs are auto-assigned based on unique `process_id` values.

---

## Scheduler Policies

| Policy | CLI Name | Description |
| ------ | -------- | ----------- |
| **Round Robin** | `rr` | Classic request-per-turn rotation among active users. |
| **Deficit Round Robin** | `drr` | Byte-level fairness with quantum allocation. Supports weights. |
| **Quick Fair Queuing** | `qfq` | Virtual time scheduling for weighted fairness. |
| **FLIN** | `flin` | Slowdown-based fairness with read/write awareness. |
| **Wear-Aware** | `wear` | FLIN + hot/cold data separation + wear leveling. |

### Comparison

| Scheduler | Request Fairness | Byte Fairness | Latency Fairness | Wear Leveling |
|-----------|------------------|---------------|------------------|---------------|
| RR | ✅ Good | ⚠️ Poor | ⚠️ Poor | ❌ None |
| DRR | ⚠️ Fair | ✅ Good | ⚠️ Poor | ❌ None |
| QFQ | ⚠️ Fair | ✅ Good | ⚠️ Fair | ❌ None |
| FLIN | ✅ Good | ✅ Good | ✅ Good | ❌ None |
| WEAR | ✅ Good | ✅ Good | ✅ Good | ✅ Yes |

---

## Wear Leveling

The **Wear-Aware Scheduler** extends FLIN with SSD wear leveling capabilities:

### Features

1. **Hot/Cold Data Classification**: Uses EWMA to track write frequency per LBA.
2. **Wear-Aware Block Allocation**: 
   - Hot data → High-wear blocks (concentrate wear)
   - Cold data → Low-wear blocks (spread wear)
3. **Wear-Biased Scheduling**: Penalizes writes to highly-worn blocks.
4. **Chip-Level Migration**: Balances load across flash chips.

### Wear Metrics

| Metric | Description |
| ------ | ----------- |
| Total Erases | Sum of all block erase operations. |
| Min/Max Erase | Block with least/most erases. |
| Wear Variance | Statistical variance of erase counts. |
| Wear CV | Coefficient of variation (lower = more uniform). |
| Est. Lifetime | Predicted remaining SSD lifespan. |

### Example Output

```
=== Wear Leveling Statistics ===
Total erases: 46043
Min erase count: 40
Max erase count: 56
Avg erase count: 44.96
Erase stddev: 2.89
Wear CV: 0.064
Est. remaining lifetime: 13320.9 time units
================================
```

---

## Metrics & Outputs

### Console Output

```
Simulation complete.
Fairness Index (combined): 0.484037
Fairness Index (throughput): 0.408198
Fairness Index (latency): 0.559875
Throughput (MB/s): 257.85
Average latency (s): 0.0191
Results saved to results/output.csv
Completed requests: 50000 in 23.52s
```

### Output Files

| File | Description |
| ---- | ----------- |
| `results.csv` | Per-user summary (requests, latency, bytes). |
| `results_wear.csv` | Wear leveling statistics. |
| `results_comprehensive.csv` | Combined metrics in one file. |

### Jain's Fairness Index

```
Fairness = (Σ xi)² / (n × Σ xi²)
```

- Value ranges from 1/n (worst) to 1.0 (perfect fairness).
- Computed separately for throughput and latency.

---

## Real-World Traces

### Converting blktrace Format

```bash
python scripts/convert_ssdtrace.py traces/ssdtrace-00 \
    --output traces/converted/ssdtrace.csv \
    --max-requests 50000
```

### Converting Meta Baleen/Tectonic Traces

```bash
python scripts/convert_baleen_trace.py traces/baleen/region1.csv \
    --output traces/converted/baleen.csv \
    --max-requests 50000
```

### Running with Real Traces

```bash
# Test with SSDTRACE
./ssd-fairness --trace traces/converted/ssdtrace.csv --scheduler wear \
    --results results/ssdtrace_wear.csv

# Test with Baleen
./ssd-fairness --trace traces/converted/baleen.csv --scheduler wear \
    --results results/baleen_wear.csv
```

---

## Testing & Automation

### Run Unit Tests

```bash
cd build
ctest --output-on-failure
```

### Generate Synthetic Traces

```bash
# Basic traces
python scripts/generate_traces.py --output-dir test_data/traces

# Wear leveling test traces
python scripts/generate_wear_traces.py --output-dir traces/wear
```

### Compare Schedulers

```bash
# Run all schedulers on a trace
for sched in rr drr qfq flin wear; do
    ./ssd-fairness --trace traces/example.csv --scheduler $sched \
        --results results/example_${sched}.csv
done
```

### Batch Testing

```bash
python scripts/run_matrix.py --binary build/ssd-fairness \
    --traces test_data/traces --output-dir results/matrix
```

---

## Extending the Simulator

### Add a New Scheduler

1. Create a new class in `include/scheduler_impl.hpp`:

```cpp
class MyScheduler : public Scheduler {
public:
    void set_users(int n) override;
    void enqueue(const Request& r) override;
    std::optional<int> pick_user(double now) override;
    std::optional<Request> pop(int uid) override;
    bool empty() const override;
};
```

2. Register in `src/scheduler_factory.cpp`:

```cpp
if (policy == "my-scheduler") {
    return std::make_unique<MyScheduler>(num_users);
}
```

### Add New Metrics

1. Extend `include/metrics.hpp` with new fields.
2. Update `src/metrics.cpp` to compute and save them.
3. Modify `src/simulator.cpp` to collect the data.

### Change SSD Model

Edit `include/ssd.hpp` and `src/ssd.cpp` to add:
- Additional queue depths
- Channel contention
- Garbage collection overhead

---

## Documentation

| Document | Description |
| -------- | ----------- |
| `docs/ALGORITHM_SELECTION.md` | Scheduler selection guide. |
| `docs/WEAR_LEVELING.md` | Wear leveling implementation details. |
| `docs/REAL_WORLD_TRACES.md` | Working with real trace data. |
| `docs/SCENARIO_ANALYSIS.md` | Test scenario descriptions. |

---

## License

This project is for educational purposes. See individual file headers for attribution.

---

## Support & Contributions

Issues and pull requests are welcome. When contributing:

1. Run tests and ensure they pass.
2. Include documentation for new features.
3. Follow the existing code style.

Enjoy experimenting with SSD fairness algorithms!

---

## MQSim Industrial Simulator Evaluation

In addition to our lightweight C++ simulator, we have integrated the Wear-Aware scheduling algorithm into **MQSim**, an industry-standard SSD simulator published at FAST 2018. This provides validation of our algorithm in a realistic, full-featured SSD simulation environment.

### Key Features

The MQSim integration includes:

1. **FTL-Level Hot/Cold Data Classification**: EWMA-based write frequency tracking per LPA
2. **Wear-Aware Block Allocation**: Hot data → high-wear blocks, cold data → low-wear blocks
3. **Wear-Aware GC Policy**: Garbage collection that considers both invalid pages and erase counts
4. **TSU-Level Wear-Biased Scheduling**: Transaction scheduling with wear awareness

### Experimental Results

Tested with **Meta Tectonic storage traces** across 6 regions:

| Metric | Improvement |
|--------|-------------|
| **Wear CV** | -48% (more uniform wear distribution) |
| **Max Block Erase** | -73% (extended SSD lifetime) |
| **Slowdown Fairness** | No degradation |

### Usage

See the [MQSim/WEAR_AWARE_README.md](MQSim/WEAR_AWARE_README.md) for detailed documentation on:
- Building and running MQSim with wear-aware features
- Configuration options
- Trace conversion utilities
- Experimental reproduction

### Reference

The base MQSim simulator is from:
> Tavakkol et al., "MQSim: A Framework for Enabling Realistic Studies of Modern Multi-Queue SSD Devices", FAST 2018
