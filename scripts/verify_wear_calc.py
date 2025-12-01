#!/usr/bin/env python3
"""Verify wear calculation expectations."""

import os
import csv

def analyze_trace(trace_path, page_size=4096, pages_per_block=256):
    """Analyze a trace to predict expected wear metrics."""
    
    if not os.path.exists(trace_path):
        print(f"Trace not found: {trace_path}")
        return
    
    total_reads = 0
    total_writes = 0
    total_read_bytes = 0
    total_write_bytes = 0
    
    with open(trace_path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            op_type = row.get('type', '').upper()
            size = int(row.get('size', 0))
            
            if op_type == 'READ':
                total_reads += 1
                total_read_bytes += size
            elif op_type == 'WRITE':
                total_writes += 1
                total_write_bytes += size
    
    total_requests = total_reads + total_writes
    
    # Calculate expected page writes
    total_pages_written = total_write_bytes // page_size
    
    # Calculate expected erases (simplified: all writes go to same block initially)
    # In reality, writes are distributed across blocks
    block_size = pages_per_block * page_size
    expected_erases_min = total_write_bytes // block_size
    
    print(f"\n=== Trace Analysis: {os.path.basename(trace_path)} ===")
    print(f"Total requests: {total_requests}")
    print(f"  Reads:  {total_reads} ({total_reads/total_requests*100:.1f}%)")
    print(f"  Writes: {total_writes} ({total_writes/total_requests*100:.1f}%)")
    print(f"\nData volume:")
    print(f"  Read bytes:  {total_read_bytes / (1024*1024*1024):.2f} GB")
    print(f"  Write bytes: {total_write_bytes / (1024*1024*1024):.2f} GB")
    print(f"\nWear estimation (page_size={page_size}, pages_per_block={pages_per_block}):")
    print(f"  Block size: {block_size / (1024*1024):.2f} MB")
    print(f"  Total pages written: {total_pages_written:,}")
    print(f"  Expected erases (minimum): {expected_erases_min:,}")
    
    return {
        'total_requests': total_requests,
        'reads': total_reads,
        'writes': total_writes,
        'write_bytes': total_write_bytes,
        'pages_written': total_pages_written,
        'expected_erases': expected_erases_min
    }


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.dirname(script_dir)
    traces_dir = os.path.join(project_dir, 'traces')
    results_dir = os.path.join(project_dir, 'results')
    
    output_path = os.path.join(results_dir, 'wear_analysis.txt')
    
    import sys
    with open(output_path, 'w', encoding='utf-8') as f:
        # Redirect stdout to file
        old_stdout = sys.stdout
        sys.stdout = f
        
        print("=" * 60)
        print("WEAR CALCULATION VERIFICATION")
        print("=" * 60)
        
        # Analyze key traces
        traces = [
            'baleen/Region2.csv',
            'comprehensive/hot_spot.csv',
        ]
        
        for trace in traces:
            trace_path = os.path.join(traces_dir, trace)
            if os.path.exists(trace_path):
                analyze_trace(trace_path)
            else:
                print(f"\nTrace not found: {trace}")
        
        sys.stdout = old_stdout
    
    # Read and print results
    with open(output_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    print(f"Results written to: {output_path}")
    print(content)


if __name__ == '__main__':
    main()

