#!/usr/bin/env python3
"""
Synthetic trace generator for the SSD fairness simulator.

Produces a suite of workloads with varied characteristics:
- Small/medium/large traces
- High-throughput vs. low-throughput mixes
- Read-heavy, write-heavy, and balanced mixes
- Adversarial patterns (tiny I/Os vs. large sequential I/Os)
- Hot/cold data distribution patterns (for wear leveling evaluation)
- Access locality patterns (sequential, random, mixed)

Traces are emitted under test_data/traces by default for repeatable testing.
"""

import argparse
import csv
import random
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


def generate_stream(
    user_id: int,
    count: int,
    gap_range: Tuple[int, int],
    size_choices: Iterable[int],
    read_ratio: float,
    rng: random.Random,
    start_ts: int = 0,
    process_label: str = "",
    address_mode: str = "sequential",  # sequential, random, hotspot
    address_range: int = 0,  # For random/hotspot modes
    hotspot_ratio: float = 0.8,  # Ratio of accesses to hotspot addresses
    num_hotspots: int = 4,  # Number of hotspot addresses
) -> List[Dict]:
    """
    Generate a stream of I/O requests.
    
    Args:
        user_id: User/tenant ID
        count: Number of requests to generate
        gap_range: (min, max) inter-arrival time in microseconds
        size_choices: List of possible request sizes
        read_ratio: Fraction of reads (0.0-1.0)
        rng: Random number generator
        start_ts: Starting timestamp
        process_label: Process name label
        address_mode: Address generation mode
            - "sequential": Addresses increase sequentially
            - "random": Random addresses within address_range
            - "hotspot": Mix of hotspot and random addresses
        address_range: Address space size for random/hotspot modes
        hotspot_ratio: Fraction of accesses to hotspot addresses (hotspot mode)
        num_hotspots: Number of hotspot addresses (hotspot mode)
    """
    ts = start_ts
    addr = 0
    rows = []
    label = process_label or f"tenant{user_id}"
    
    # Pre-generate hotspot addresses
    if address_mode == "hotspot" and address_range > 0:
        hotspot_addrs = [rng.randint(0, address_range) * 4096 for _ in range(num_hotspots)]
    else:
        hotspot_addrs = []
    
    for _ in range(count):
        ts += rng.randint(gap_range[0], gap_range[1])
        size = rng.choice(list(size_choices))
        op = "READ" if rng.random() < read_ratio else "WRITE"
        
        # Determine address based on mode
        if address_mode == "sequential":
            current_addr = addr
            addr += size
        elif address_mode == "random" and address_range > 0:
            current_addr = rng.randint(0, address_range) * 4096
        elif address_mode == "hotspot" and hotspot_addrs:
            if rng.random() < hotspot_ratio:
                # Access a hotspot
                current_addr = rng.choice(hotspot_addrs)
            else:
                # Random access
                current_addr = rng.randint(0, address_range) * 4096
        else:
            current_addr = addr
            addr += size
        
        rows.append(
            {
                "timestamp": ts,
                "process_id": label,
                "user_id": user_id,
                "type": op,
                "address": hex(current_addr),
                "size": size,
            }
        )
    return rows


def write_trace(rows: List[Dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "process_id", "user_id", "type", "address", "size"]
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def build_workloads(seed: int) -> Dict[str, List[Dict]]:
    rng = random.Random(seed)
    workloads: Dict[str, List[Dict]] = {}

    workloads["small_mixed"] = []
    for uid in range(3):
        workloads["small_mixed"].extend(
            generate_stream(uid, 20, (50, 200), [4096, 8192], 0.6, rng)
        )

    workloads["medium_balanced"] = []
    for uid in range(4):
        workloads["medium_balanced"].extend(
            generate_stream(uid, 80, (20, 120), [4096, 4096 * 4], 0.5, rng)
        )

    workloads["large_bursty"] = []
    for uid in range(6):
        workloads["large_bursty"].extend(
            generate_stream(uid, 200, (5, 80), [4096, 8192, 16384], 0.55, rng)
        )

    workloads["high_vs_low"] = []
    workloads["high_vs_low"].extend(
        generate_stream(0, 120, (2, 15), [4096], 0.7, rng, process_label="highrate")
    )
    workloads["high_vs_low"].extend(
        generate_stream(1, 40, (150, 400), [16384], 0.7, rng, process_label="lowrate")
    )

    workloads["read_heavy"] = []
    for uid in range(3):
        workloads["read_heavy"].extend(
            generate_stream(uid, 60, (30, 120), [4096, 8192], 0.9, rng)
        )

    workloads["write_heavy"] = []
    for uid in range(3):
        workloads["write_heavy"].extend(
            generate_stream(uid, 60, (30, 120), [4096, 8192, 32768], 0.1, rng)
        )

    workloads["balanced_rw"] = []
    for uid in range(4):
        workloads["balanced_rw"].extend(
            generate_stream(uid, 70, (40, 200), [4096, 12288], 0.5, rng)
        )

    # Adversarial: tenant0 issues tiny 4K ops rapidly, tenant1 issues large 128K
    # sequential writes slowly.
    workloads["adversarial"] = []
    workloads["adversarial"].extend(
        generate_stream(0, 160, (1, 10), [4096], 0.8, rng, process_label="tiny-ops")
    )
    workloads["adversarial"].extend(
        generate_stream(1, 40, (200, 600), [131072], 0.2, rng, process_label="bulk-ops")
    )

    # ========== WEAR LEVELING WORKLOADS ==========
    # These workloads are designed to evaluate wear-aware scheduling effectiveness
    
    # Hot data workload: Few addresses receive most writes (causes wear imbalance)
    # 80% of writes go to 4 hotspot addresses per user
    workloads["wear_hot_data"] = []
    for uid in range(4):
        workloads["wear_hot_data"].extend(
            generate_stream(
                uid, 500, (1, 10), [4096], 0.2, rng,  # 80% writes
                process_label=f"hot_user{uid}",
                address_mode="hotspot",
                address_range=10000,
                hotspot_ratio=0.8,
                num_hotspots=4,
            )
        )
    
    # Cold data workload: Writes distributed uniformly across large address range
    # Good for testing wear leveling effectiveness
    workloads["wear_cold_data"] = []
    for uid in range(4):
        workloads["wear_cold_data"].extend(
            generate_stream(
                uid, 500, (5, 20), [4096], 0.2, rng,  # 80% writes
                process_label=f"cold_user{uid}",
                address_mode="random",
                address_range=100000,
            )
        )
    
    # Mixed hot/cold workload: Some users have hotspots, others don't
    # User 0,1: Hot (concentrated writes)
    # User 2,3: Cold (distributed writes)
    workloads["wear_mixed"] = []
    for uid in [0, 1]:
        workloads["wear_mixed"].extend(
            generate_stream(
                uid, 400, (1, 8), [4096], 0.1, rng,  # 90% writes, high rate
                process_label=f"hot{uid}",
                address_mode="hotspot",
                address_range=5000,
                hotspot_ratio=0.9,
                num_hotspots=2,
            )
        )
    for uid in [2, 3]:
        workloads["wear_mixed"].extend(
            generate_stream(
                uid, 200, (20, 50), [4096], 0.3, rng,  # 70% writes, low rate
                process_label=f"cold{uid}",
                address_mode="random",
                address_range=50000,
            )
        )
    
    # Skewed workload: Simulates real-world wear imbalance patterns
    # User 0: Logger (continuous small writes to few addresses)
    # User 1: Backup (periodic large sequential writes)
    # User 2: Reader (mostly reads, occasional writes)
    # User 3: Bursty (burst writes followed by idle)
    workloads["wear_skewed"] = []
    # Logger: continuous small writes
    workloads["wear_skewed"].extend(
        generate_stream(
            0, 600, (1, 5), [4096], 0.05, rng,  # 95% writes
            process_label="logger",
            address_mode="hotspot",
            address_range=100,
            hotspot_ratio=0.95,
            num_hotspots=8,
        )
    )
    # Backup: periodic large writes
    workloads["wear_skewed"].extend(
        generate_stream(
            1, 60, (100, 300), [262144], 0.0, rng,  # 100% writes
            process_label="backup",
            address_mode="sequential",
        )
    )
    # Reader: mostly reads
    workloads["wear_skewed"].extend(
        generate_stream(
            2, 400, (10, 40), [4096], 0.9, rng,  # 90% reads
            process_label="reader",
            address_mode="random",
            address_range=10000,
        )
    )
    # Bursty: burst writes
    workloads["wear_skewed"].extend(
        generate_stream(
            3, 150, (2, 8), [4096], 0.1, rng,  # 90% writes in bursts
            process_label="bursty",
            address_mode="hotspot",
            address_range=1000,
            hotspot_ratio=0.7,
            num_hotspots=10,
        )
    )
    
    # High locality workload: Tests sequential access patterns
    workloads["wear_sequential"] = []
    for uid in range(4):
        workloads["wear_sequential"].extend(
            generate_stream(
                uid, 300, (5, 15), [4096, 8192, 16384], 0.3, rng,
                process_label=f"seq{uid}",
                address_mode="sequential",
            )
        )
    
    # Random access workload: Tests random access patterns
    workloads["wear_random"] = []
    for uid in range(4):
        workloads["wear_random"].extend(
            generate_stream(
                uid, 300, (5, 15), [4096, 8192, 16384], 0.3, rng,
                process_label=f"rand{uid}",
                address_mode="random",
                address_range=100000,
            )
        )

    for rows in workloads.values():
        rows.sort(key=lambda r: (r["timestamp"], r["user_id"]))
    return workloads


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic traces")
    parser.add_argument("--output-dir", default="test_data/traces", help="Directory for generated CSV traces")
    parser.add_argument("--seed", type=int, default=42, help="Base random seed")
    parser.add_argument(
        "--workloads",
        nargs="*",
        default=["all"],
        help="Subset of workloads to emit (default: all)",
    )
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    workloads = build_workloads(args.seed)
    requested = set(args.workloads)
    if "all" in requested:
        requested = set(workloads.keys())

    for name, rows in workloads.items():
        if name not in requested:
            continue
        path = out_dir / f"{name}.csv"
        write_trace(rows, path)
        print(f"Wrote {path} ({len(rows)} requests)")


if __name__ == "__main__":
    main()
