#!/usr/bin/env python3
"""Run wear test and save results."""

import os
import subprocess
import sys

def main():
    project_dir = r"C:\ssd-fairness-feature-metrics-fairness"
    exe_path = os.path.join(project_dir, "build", "Release", "ssd-fairness.exe")
    trace_path = os.path.join(project_dir, "traces", "baleen", "Region2.csv")
    results_path = os.path.join(project_dir, "results", "wear_python_test.csv")
    output_path = os.path.join(project_dir, "results", "wear_python_output.txt")
    
    # Check if exe exists
    if not os.path.exists(exe_path):
        with open(output_path, 'w') as f:
            f.write(f"ERROR: Executable not found at {exe_path}\n")
        return 1
    
    # Check if trace exists
    if not os.path.exists(trace_path):
        with open(output_path, 'w') as f:
            f.write(f"ERROR: Trace not found at {trace_path}\n")
        return 1
    
    # Run simulator
    cmd = [
        exe_path,
        "--trace", trace_path,
        "--scheduler", "wear",
        "--wear-blocks", "64",
        "--results", results_path
    ]
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
            cwd=project_dir
        )
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(f"Command: {' '.join(cmd)}\n")
            f.write(f"Return code: {result.returncode}\n")
            f.write(f"\n=== STDOUT ===\n{result.stdout}\n")
            f.write(f"\n=== STDERR ===\n{result.stderr}\n")
        
        print(f"Test complete. Output saved to: {output_path}")
        return result.returncode
        
    except Exception as e:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(f"ERROR: {str(e)}\n")
        return 1


if __name__ == '__main__':
    sys.exit(main())

