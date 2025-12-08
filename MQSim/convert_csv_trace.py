#!/usr/bin/env python3
"""
Convert CSV format trace to MQSim DiskSim format.

CSV format: timestamp,process_id,user_id,type,address,size
MQSim format: timestamp(ns) device_id start_sector sector_count type(0=write,1=read)
"""

import sys
import csv

def convert_trace(input_file, output_file, max_requests=None):
    """Convert CSV trace to MQSim format."""
    
    count = 0
    
    with open(input_file, 'r') as fin, open(output_file, 'w') as fout:
        reader = csv.DictReader(fin)
        
        for row in reader:
            try:
                timestamp_ns = int(row['timestamp'])
                
                # Parse process_id for device mapping
                process_id = row['process_id']
                device_id = int(row['user_id']) % 8
                
                # Parse type
                io_type_str = row['type'].upper()
                io_type = 1 if 'READ' in io_type_str else 0
                
                # Parse address (hex)
                address_str = row['address']
                if address_str.startswith('0x'):
                    address = int(address_str, 16)
                else:
                    address = int(address_str)
                
                # Parse size
                size = int(row['size'])
                
                # Convert to sectors (512 bytes per sector)
                start_sector = address // 512
                sector_count = max(1, size // 512)
                
                # Write in DiskSim format
                fout.write(f"{timestamp_ns} {device_id} {start_sector} {sector_count} {io_type}\n")
                
                count += 1
                if max_requests and count >= max_requests:
                    break
                    
            except (ValueError, KeyError) as e:
                continue
    
    print(f"Converted {count} requests to {output_file}")
    return count

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python convert_csv_trace.py <input.csv> <output.trace> [max_requests]")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    max_requests = int(sys.argv[3]) if len(sys.argv) > 3 else None
    
    convert_trace(input_file, output_file, max_requests)

