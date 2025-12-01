#!/usr/bin/env python3
"""Convert blktrace format to simulator CSV format."""

import os
import gzip

def convert_blktrace_to_csv(input_path, output_path, max_events=30000):
    """Convert blktrace to simulator CSV format."""
    
    # Open input file
    if input_path.endswith('.gz'):
        infile = gzip.open(input_path, 'rt', encoding='utf-8', errors='ignore')
    else:
        infile = open(input_path, 'r', encoding='utf-8', errors='ignore')
    
    # Process to user mapping
    process_to_uid = {}
    next_uid = 0
    
    events = []
    stats = {'read': 0, 'write': 0, 'total_bytes': 0}
    
    try:
        for line in infile:
            parts = line.strip().split()
            if len(parts) < 10:
                continue
            
            try:
                timestamp = float(parts[3])
                pid = parts[4]
                action = parts[5]
                rwbs = parts[6]
                
                # Only process Q (queue) events
                if action != 'Q':
                    continue
                
                # Check for LBA + sectors format
                if parts[8] != '+':
                    continue
                
                lba = int(parts[7])
                sectors = int(parts[9])
                size_bytes = sectors * 512
                
                # Get process name from [name] at end
                process_name = pid
                if parts[-1].startswith('[') and parts[-1].endswith(']'):
                    process_name = parts[-1][1:-1]
                
                # Create unique process ID with PID
                process_id = f"{process_name}_{pid}"
                
                # Assign user ID
                if process_id not in process_to_uid:
                    process_to_uid[process_id] = next_uid
                    next_uid += 1
                uid = process_to_uid[process_id]
                
                # Determine operation type
                op_type = 'WRITE' if 'W' in rwbs.upper() else 'READ'
                if op_type == 'READ':
                    stats['read'] += 1
                else:
                    stats['write'] += 1
                stats['total_bytes'] += size_bytes
                
                # Convert timestamp to microseconds
                ts_us = int(timestamp * 1_000_000)
                
                # Calculate byte address from LBA (sector * 512)
                byte_addr = lba * 512
                
                events.append({
                    'ts': ts_us,
                    'process': process_id,
                    'uid': uid,
                    'op': op_type,
                    'addr': byte_addr,
                    'size': size_bytes
                })
                
                if len(events) >= max_events:
                    break
                    
            except (ValueError, IndexError):
                continue
                
    finally:
        infile.close()
    
    # Write output CSV
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write("timestamp,process_id,user_id,type,address,size\n")
        for evt in events:
            f.write(f"{evt['ts']},{evt['process']},{evt['uid']},{evt['op']},0x{evt['addr']:x},{evt['size']}\n")
    
    return len(events), stats, process_to_uid


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    trace_dir = os.path.join(os.path.dirname(script_dir), 'traces')
    
    print("=" * 60)
    print("SSDTRACE Conversion Report")
    print("=" * 60)
    
    # Check for ssdtrace files
    files_to_convert = [
        ('ssdtrace-sample', 'ssdtrace-sample.csv', 10000),
        ('ssdtrace-00/ssdtrace-00', 'ssdtrace-00.csv', 30000),
    ]
    
    for input_name, output_name, max_events in files_to_convert:
        input_path = os.path.join(trace_dir, input_name)
        output_path = os.path.join(trace_dir, output_name)
        
        if not os.path.exists(input_path):
            print(f"\nFile not found: {input_name}")
            continue
        
        print(f"\n{'='*50}")
        print(f"Converting: {input_name}")
        print(f"{'='*50}")
        
        try:
            count, stats, processes = convert_blktrace_to_csv(input_path, output_path, max_events)
            
            print(f"Events converted: {count}")
            if count > 0:
                print(f"Reads: {stats['read']} ({stats['read']/count*100:.1f}%)")
                print(f"Writes: {stats['write']} ({stats['write']/count*100:.1f}%)")
            print(f"Total I/O: {stats['total_bytes'] / (1024*1024):.2f} MB")
            print(f"Number of users: {len(processes)}")
            print(f"\nOutput: {output_path}")
            
        except Exception as e:
            print(f"Error: {str(e)}")
            import traceback
            traceback.print_exc()


if __name__ == '__main__':
    main()

