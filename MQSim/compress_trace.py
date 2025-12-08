#!/usr/bin/env python3
"""Compress trace timestamps to make requests arrive faster."""
import sys

input_file = sys.argv[1]
output_file = sys.argv[2]
compression = float(sys.argv[3]) if len(sys.argv) > 3 else 1000  # Compress time by 1000x

with open(input_file, 'r') as fin, open(output_file, 'w') as fout:
    for line in fin:
        parts = line.strip().split()
        if len(parts) >= 5:
            ts = int(int(parts[0]) / compression)
            fout.write(f"{ts} {parts[1]} {parts[2]} {parts[3]} {parts[4]}\n")

print(f"Compressed {input_file} -> {output_file} (time / {compression})")

