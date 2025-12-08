#!/usr/bin/env python3
"""
Convert Tectonic/Azure Storage Trace to MQSim DiskSim format.
Ensures timestamps are monotonically increasing.
"""

import sys
import os
import glob

def convert_region(region_path, output_file, max_requests=None):
    """Convert all trace files in a region folder with sorted timestamps."""
    trace_files = sorted(glob.glob(os.path.join(region_path, "full_*_1.trace")))
    
    # First pass: collect all requests with timestamps
    requests = []
    
    for trace_file in trace_files:
        print(f"Reading {trace_file}...")
        with open(trace_file, 'r') as fin:
            for line in fin:
                parts = line.strip().split()
                if len(parts) < 8:
                    continue
                
                try:
                    io_offset = int(parts[1])
                    io_size = int(parts[2])
                    timestamp = float(parts[3])
                    op_name = int(parts[4])
                    user_namespace = int(parts[6])
                except (ValueError, IndexError):
                    continue
                
                if op_name not in [1, 2, 3]:
                    continue
                
                device_id = user_namespace % 8
                start_sector = (io_offset // 512) % (1024 * 1024 * 100)
                sector_count = min(max(1, io_size // 512), 256)
                io_type = 1 if op_name in [1, 3] else 0
                
                requests.append((timestamp, device_id, start_sector, sector_count, io_type))
                
                if max_requests and len(requests) >= max_requests:
                    break
        
        if max_requests and len(requests) >= max_requests:
            break
    
    # Sort by timestamp
    print(f"Sorting {len(requests)} requests by timestamp...")
    requests.sort(key=lambda x: x[0])
    
    # Write with monotonically increasing timestamps
    print(f"Writing to {output_file}...")
    first_timestamp = requests[0][0] if requests else 0
    
    with open(output_file, 'w') as fout:
        for ts, dev_id, start_sec, sec_cnt, io_type in requests:
            timestamp_ns = int((ts - first_timestamp) * 1e9)
            fout.write(f"{timestamp_ns} {dev_id} {start_sec} {sec_cnt} {io_type}\n")
    
    print(f"Total converted: {len(requests)} requests to {output_file}")
    return len(requests)

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python convert_tectonic_trace.py <region_folder> <output.trace> [max_requests]")
        sys.exit(1)
    
    region_path = sys.argv[1]
    output_file = sys.argv[2]
    max_requests = int(sys.argv[3]) if len(sys.argv) > 3 else None
    
    convert_region(region_path, output_file, max_requests)
