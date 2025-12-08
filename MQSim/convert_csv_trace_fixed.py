#!/usr/bin/env python3
"""
Convert CSV format trace to MQSim DiskSim format.
Limits sector count to reasonable values.
"""

import sys
import csv

def convert_trace(input_file, output_file, max_requests=None):
    """Convert CSV trace to MQSim format."""
    
    count = 0
    max_sector_count = 256  # Limit to 128KB per request (256 * 512 bytes)
    
    with open(input_file, 'r') as fin, open(output_file, 'w') as fout:
        reader = csv.DictReader(fin)
        
        for row in reader:
            try:
                timestamp_ns = int(row['timestamp'])
                
                device_id = int(row['user_id']) % 8
                
                io_type_str = row['type'].upper()
                io_type = 1 if 'READ' in io_type_str else 0
                
                address_str = row['address']
                if address_str.startswith('0x'):
                    address = int(address_str, 16)
                else:
                    address = int(address_str)
                
                size = int(row['size'])
                
                # Convert to sectors (512 bytes per sector)
                start_sector = (address // 512) % (1024 * 1024 * 100)  # Limit to 50GB address space
                sector_count = min(max(1, size // 512), max_sector_count)
                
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
        print("Usage: python convert_csv_trace_fixed.py <input.csv> <output.trace> [max_requests]")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    max_requests = int(sys.argv[3]) if len(sys.argv) > 3 else None
    
    convert_trace(input_file, output_file, max_requests)

