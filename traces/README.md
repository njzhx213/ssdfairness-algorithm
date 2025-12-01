# SSD Fairness Simulator - Trace File Format

This directory contains I/O request traces for the SSD fairness simulator.

## Supported Formats

The simulator supports **three** trace formats:

### 1. Standard CSV (6 fields) - Recommended

```csv
timestamp,process_id,user_id,type,address,size
0,hot_user0,0,WRITE,0x0,4096
100,hot_user1,1,READ,0x1000000,8192
```

| Field | Type | Description |
|-------|------|-------------|
| `timestamp` | integer | Request arrival time in **microseconds** |
| `process_id` | string | Process/application identifier |
| `user_id` | integer | User/tenant ID for fairness scheduling |
| `type` | string | `READ` or `WRITE` (case-insensitive) |
| `address` | integer/hex | Logical block address (LBA), supports `0x` hex format |
| `size` | integer | Request size in **bytes** |

### 2. Simple CSV (5 fields)

```csv
timestamp,process_id,type,address,size
0,process1,READ,1048576,4096
100,process2,WRITE,2097152,4096
```

- `user_id` is auto-assigned based on unique `process_id` values
- Good for simple traces without explicit user mapping

### 3. blktrace Format (Linux standard)

```
259,2    0        1     0.000000000  4020  Q   R 282624 + 8 [java]
```

Standard Linux `blktrace` output format. Only `Q` (queue) events are processed.

| Field | Description |
|-------|-------------|
| `259,2` | Device major,minor |
| `0` | CPU |
| `1` | Sequence number |
| `0.000000000` | Timestamp (seconds) |
| `4020` | PID |
| `Q` | Action (Q=queue, we only use this) |
| `R` | Operation (R=read, W=write) |
| `282624` | LBA (sector number) |
| `+ 8` | Sector count |
| `[java]` | Process name |

## Directory Structure

```
traces/
├── example.csv              # Basic example
├── ssdtrace-sample          # YCSB RocksDB blktrace (10K lines)
├── ssdtrace-00/             # Full YCSB trace (5GB)
├── competition/             # Algorithm competition traces
├── comprehensive/           # Diverse workload patterns
├── validation/              # Algorithm validation traces
├── scenarios/               # Specific scenario tests
├── adversarial/             # Security/robustness tests
├── baleen/                  # Real-world Baleen traces (Meta)
└── storage/                 # CMU Baleen production traces
```

## Usage Examples

### Basic Simulation

```bash
# Round Robin scheduler
./build/Release/ssd-fairness.exe --trace traces/example.csv --scheduler rr

# Deficit Round Robin (byte fairness)
./build/Release/ssd-fairness.exe --trace traces/ssdtrace-sample --scheduler drr

# FLIN (slowdown fairness)
./build/Release/ssd-fairness.exe --trace traces/scenarios/flin_write_storm.csv --scheduler flin

# Wear-Aware scheduler
./build/Release/ssd-fairness.exe --trace traces/comprehensive/hot_spot.csv --scheduler wear \
    --wear-blocks 64 --wear-pe-cycles 3000 --wear-bias 0.3
```

### Wear-Aware Options

| Option | Default | Description |
|--------|---------|-------------|
| `--wear-blocks` | 64 | Number of flash blocks to simulate |
| `--wear-pe-cycles` | 3000 | Maximum P/E cycles per block |
| `--wear-hot-threshold` | 10.0 | Writes/sec threshold for "hot" data |
| `--wear-bias` | 0.2 | Wear bias strength (0-1) |
| `--wear-pages` | 256 | Pages per block |
| `--wear-page-size` | 4096 | Bytes per page |

## Included Traces

### ssdtrace-sample (YCSB RocksDB)
- **Source**: [SNIA IOTTA YCSB RocksDB SSD Traces](https://iotta.snia.org/traces/block-io)
- **Format**: blktrace
- **Operations**: 100% READ
- **Users**: 17 Java processes
- **Duration**: ~0.35 seconds
- **Size**: 10,000 lines (sample)

### Baleen Traces (Meta Flash Cache)
- **Source**: [CMU Baleen Traces](https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/)
- **Format**: Custom (converted to CSV)
- **Operations**: ~80% READ, ~20% WRITE
- **Use Case**: Production flash cache workloads

## Output Metrics

| Metric | Description |
|--------|-------------|
| `Request Fairness` | Jain's index on request counts |
| `Byte Fairness` | Jain's index on bytes transferred |
| `Latency Fairness` | Jain's index on inverse latency |
| `Slowdown Fairness` | FLIN metric: min(slowdown) / max(slowdown) |

### Wear-Aware Metrics (with `--scheduler wear`)

| Metric | Description |
|--------|-------------|
| `Total Erases` | Total block erase operations |
| `Min/Max/Avg Erase` | Erase count distribution |
| `Wear CV` | Coefficient of Variation (lower = more uniform) |
| `Estimated Lifetime` | Based on most-worn block reaching P/E limit |
| `Hot Flips Detected` | Number of hot↔cold pattern changes |
| `Migrations` | Number of data migrations for wear leveling |

## Generating Traces

```bash
# Comprehensive traces (9 patterns)
python scripts/generate_comprehensive_traces.py

# Adversarial traces (security tests)
python scripts/generate_adversarial_wear_traces.py

# Validation traces (algorithm-specific)
python scripts/generate_validation_traces.py
```

## Tips

1. **blktrace support**: Our trace reader natively supports Linux blktrace format
2. **Large traces**: The simulator efficiently handles multi-GB trace files
3. **Header detection**: CSV headers are automatically detected and skipped
4. **Comments**: Lines starting with `#` are ignored
