#!/usr/bin/env python3
"""
Convert Azure Storage Trace to MQSim DiskSim format.

Storage format: block_id io_offset io_size op_time op_name pipeline user_namespace user_name
MQSim format: timestamp(ns) device_id start_sector sector_count type(0=write,1=read)
"""

import sys
import os

def convert_trace(input_file, output_file, max_requests=50000):
    """Convert storage trace to MQSim format."""
    
    first_timestamp = None
    count = 0
    
    with open(input_file, 'r') as fin, open(output_file, 'w') as fout:
        for line in fin:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            parts = line.split()
            if len(parts) < 8:
                continue
            
            try:
                block_id = int(parts[0])
                io_offset = int(parts[1])
                io_size = int(parts[2])
                op_time = float(parts[3])
                op_name = int(parts[4])
                pipeline = int(parts[5])
                user_namespace = int(parts[6])
                user_name = int(parts[7])
            except (ValueError, IndexError):
                continue
            
            # Skip non-read/write operations
            if op_name not in [1, 2, 3]:
                continue
            
            # Convert timestamp to nanoseconds (relative to first request)
            if first_timestamp is None:
                first_timestamp = op_time
            timestamp_ns = int((op_time - first_timestamp) * 1e9)
            
            # Use user_namespace as device/stream ID (for multi-tenant)
            device_id = user_namespace % 8  # Limit to 8 streams
            
            # Convert offset and size to sectors (512 bytes per sector)
            start_sector = io_offset // 512
            sector_count = max(1, io_size // 512)
            
            # Convert op_name: 1=read->1, 2=write->0, 3=read->1
            io_type = 1 if op_name in [1, 3] else 0
            
            # Write in DiskSim format
            fout.write(f"{timestamp_ns} {device_id} {start_sector} {sector_count} {io_type}\n")
            
            count += 1
            if count >= max_requests:
                break
    
    print(f"Converted {count} requests to {output_file}")
    return count

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python convert_storage_trace.py <input_trace> <output_trace> [max_requests]")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    max_requests = int(sys.argv[3]) if len(sys.argv) > 3 else 50000
    
    convert_trace(input_file, output_file, max_requests)


