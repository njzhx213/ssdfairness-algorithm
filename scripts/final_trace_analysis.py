#!/usr/bin/env python3
"""
Final Comprehensive Trace Analysis
Analyzes read-related (Baleen) and write-related (ssdtrace) traces
with all schedulers and generates complete metrics report.
"""

import os
import sys
import subprocess
import json
import csv
from datetime import datetime
from collections import defaultdict

# Configuration
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
BUILD_DIR = os.path.join(PROJECT_DIR, "build", "Release")
RESULTS_DIR = os.path.join(PROJECT_DIR, "results", "final_analysis")
TRACES_DIR = os.path.join(PROJECT_DIR, "traces")

SIMULATOR = os.path.join(BUILD_DIR, "ssd-fairness.exe")

# Schedulers to test
SCHEDULERS = ["rr", "drr", "qfq", "flin", "wear"]

# Traces to analyze
TRACES = {
    "read_heavy": {
        "name": "Baleen Region4 (Read-Heavy)",
        "path": "baleen/Region2.csv",
        "description": "Meta production flash cache, ~80% read"
    },
    "write_heavy": {
        "name": "SSDTrace Sample (Write-Heavy)",  
        "path": "ssdtrace-sample",
        "description": "YCSB RocksDB blktrace, mixed workload"
    }
}

def ensure_dirs():
    """Create output directories."""
    os.makedirs(RESULTS_DIR, exist_ok=True)

def run_simulation(trace_path, scheduler, output_prefix, wear_blocks=64):
    """Run a single simulation and return results."""
    full_trace = os.path.join(TRACES_DIR, trace_path)
    output_csv = os.path.join(RESULTS_DIR, f"{output_prefix}_{scheduler}.csv")
    
    cmd = [
        SIMULATOR,
        "--trace", full_trace,
        "--scheduler", scheduler,
        "--results", output_csv
    ]
    
    # Add wear-aware options
    if scheduler == "wear":
        cmd.extend([
            "--wear-blocks", str(wear_blocks),
            "--wear-pe-cycles", "3000",
            "--wear-hot-threshold", "10",
            "--wear-bias", "0.3"
        ])
    
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=300,
            cwd=PROJECT_DIR
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "output_csv": output_csv
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Timeout"}
    except Exception as e:
        return {"success": False, "error": str(e)}

def parse_simulation_output(stdout):
    """Parse stdout for key metrics."""
    metrics = {}
    
    lines = stdout.split('\n')
    for line in lines:
        line = line.strip()
        
        # Parse fairness metrics
        if "Request Fairness" in line:
            try:
                metrics["request_fairness"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Byte Fairness" in line:
            try:
                metrics["byte_fairness"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Latency Fairness" in line or "Fairness Index (latency)" in line:
            try:
                metrics["latency_fairness"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Slowdown Fairness" in line:
            try:
                metrics["slowdown_fairness"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Completed" in line and "requests" in line:
            try:
                metrics["completed_requests"] = int(line.split(":")[1].split()[0].strip())
            except: pass
        elif "Simulation time" in line:
            try:
                metrics["simulation_time"] = float(line.split(":")[1].split()[0].strip())
            except: pass
        
        # Wear metrics
        elif "Total erases" in line:
            try:
                metrics["total_erases"] = int(line.split(":")[-1].strip())
            except: pass
        elif "Min erase count" in line:
            try:
                metrics["min_erase"] = int(line.split(":")[-1].strip())
            except: pass
        elif "Max erase count" in line:
            try:
                metrics["max_erase"] = int(line.split(":")[-1].strip())
            except: pass
        elif "Avg erase count" in line:
            try:
                metrics["avg_erase"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Wear CV" in line:
            try:
                metrics["wear_cv"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Erase stddev" in line:
            try:
                metrics["erase_stddev"] = float(line.split(":")[-1].strip())
            except: pass
        elif "Est. remaining lifetime" in line:
            try:
                val = line.split(":")[-1].strip().split()[0]
                metrics["estimated_lifetime"] = float(val)
            except: pass
        elif "Hot-flip attacks" in line:
            try:
                metrics["hot_flip_detected"] = int(line.split(":")[-1].strip())
            except: pass
        elif "Migrations" in line:
            try:
                metrics["migrations"] = int(line.split(":")[-1].strip())
            except: pass
    
    return metrics

def parse_results_csv(csv_path):
    """Parse per-user metrics from results CSV."""
    if not os.path.exists(csv_path):
        return None
    
    users = []
    try:
        with open(csv_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                users.append({
                    "user_id": int(row.get("user_id", 0)),
                    "completed": int(row.get("completed", 0)),
                    "avg_latency": float(row.get("avg_latency_s", 0)),
                    "throughput": float(row.get("avg_throughput_bytes_per_s", 0)),
                    "total_bytes": int(row.get("total_bytes", 0))
                })
    except Exception as e:
        print(f"  Warning: Could not parse {csv_path}: {e}")
        return None
    
    return users

def calculate_jains_index(values):
    """Calculate Jain's fairness index."""
    if not values or len(values) == 0:
        return 0.0
    n = len(values)
    sum_val = sum(values)
    sum_sq = sum(v*v for v in values)
    if sum_sq == 0:
        return 1.0
    return (sum_val * sum_val) / (n * sum_sq)

def analyze_trace(trace_key, trace_info):
    """Run complete analysis on a single trace."""
    print(f"\n{'='*70}")
    print(f"Analyzing: {trace_info['name']}")
    print(f"Path: {trace_info['path']}")
    print(f"Description: {trace_info['description']}")
    print(f"{'='*70}")
    
    results = {}
    
    for scheduler in SCHEDULERS:
        print(f"\n  Running {scheduler.upper()} scheduler...")
        
        sim_result = run_simulation(
            trace_info['path'],
            scheduler,
            trace_key,
            wear_blocks=64
        )
        
        if not sim_result.get("success"):
            print(f"    FAILED: {sim_result.get('error', sim_result.get('stderr', 'Unknown error'))}")
            results[scheduler] = {"success": False}
            continue
        
        # Parse metrics from stdout
        metrics = parse_simulation_output(sim_result["stdout"])
        
        # Parse per-user data from CSV
        user_data = parse_results_csv(sim_result["output_csv"])
        
        # Calculate additional fairness metrics from user data
        if user_data:
            latencies = [u["avg_latency"] for u in user_data if u["avg_latency"] > 0]
            throughputs = [u["throughput"] for u in user_data if u["throughput"] > 0]
            bytes_list = [u["total_bytes"] for u in user_data if u["total_bytes"] > 0]
            
            if latencies:
                # Latency fairness using inverse latency
                inv_latencies = [1.0/l for l in latencies]
                metrics["latency_fairness_calc"] = calculate_jains_index(inv_latencies)
            
            if throughputs:
                metrics["throughput_fairness"] = calculate_jains_index(throughputs)
            
            if bytes_list:
                metrics["byte_fairness_calc"] = calculate_jains_index(bytes_list)
            
            metrics["num_users"] = len(user_data)
            metrics["total_completed"] = sum(u["completed"] for u in user_data)
            metrics["avg_latency_overall"] = sum(latencies) / len(latencies) if latencies else 0
        
        results[scheduler] = {
            "success": True,
            "metrics": metrics,
            "user_data": user_data
        }
        
        # Print summary
        print(f"    Completed: {metrics.get('total_completed', 'N/A')} requests")
        print(f"    Latency Fairness: {metrics.get('latency_fairness', metrics.get('latency_fairness_calc', 'N/A')):.4f}")
        if scheduler == "wear" and "wear_cv" in metrics:
            print(f"    Wear CV: {metrics.get('wear_cv', 'N/A'):.4f}")
            print(f"    Total Erases: {metrics.get('total_erases', 'N/A')}")
    
    return results

def generate_report(all_results):
    """Generate comprehensive analysis report."""
    report_path = os.path.join(RESULTS_DIR, f"final_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt")
    
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write("=" * 80 + "\n")
        f.write("SSD FAIRNESS SIMULATOR - FINAL TRACE ANALYSIS REPORT\n")
        f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 80 + "\n\n")
        
        for trace_key, trace_results in all_results.items():
            trace_info = TRACES[trace_key]
            f.write(f"\n{'='*70}\n")
            f.write(f"TRACE: {trace_info['name']}\n")
            f.write(f"Path: {trace_info['path']}\n")
            f.write(f"Description: {trace_info['description']}\n")
            f.write(f"{'='*70}\n\n")
            
            # Summary table
            f.write("SCHEDULER COMPARISON\n")
            f.write("-" * 70 + "\n")
            f.write(f"{'Scheduler':<12} {'Completed':<12} {'Latency Fair':<14} {'Throughput Fair':<16} {'Wear CV':<10}\n")
            f.write("-" * 70 + "\n")
            
            for sched in SCHEDULERS:
                res = trace_results.get(sched, {})
                if not res.get("success"):
                    f.write(f"{sched.upper():<12} {'FAILED':<12}\n")
                    continue
                
                m = res.get("metrics", {})
                completed = m.get("total_completed", "N/A")
                lat_fair = m.get("latency_fairness", m.get("latency_fairness_calc", "N/A"))
                tput_fair = m.get("throughput_fairness", "N/A")
                wear_cv = m.get("wear_cv", "-")
                
                lat_str = f"{lat_fair:.4f}" if isinstance(lat_fair, float) else str(lat_fair)
                tput_str = f"{tput_fair:.4f}" if isinstance(tput_fair, float) else str(tput_fair)
                wear_str = f"{wear_cv:.4f}" if isinstance(wear_cv, float) else str(wear_cv)
                
                f.write(f"{sched.upper():<12} {str(completed):<12} {lat_str:<14} {tput_str:<16} {wear_str:<10}\n")
            
            f.write("\n")
            
            # Detailed wear metrics for wear-aware scheduler
            wear_res = trace_results.get("wear", {})
            if wear_res.get("success"):
                wm = wear_res.get("metrics", {})
                f.write("WEAR LEVELING METRICS (wear scheduler)\n")
                f.write("-" * 40 + "\n")
                f.write(f"Total Erases:        {wm.get('total_erases', 'N/A')}\n")
                f.write(f"Min Erase Count:     {wm.get('min_erase', 'N/A')}\n")
                f.write(f"Max Erase Count:     {wm.get('max_erase', 'N/A')}\n")
                f.write(f"Avg Erase Count:     {wm.get('avg_erase', 'N/A')}\n")
                f.write(f"Erase Std Dev:       {wm.get('erase_stddev', 'N/A')}\n")
                f.write(f"Wear CV:             {wm.get('wear_cv', 'N/A')}\n")
                f.write(f"Est. Lifetime:       {wm.get('estimated_lifetime', 'N/A')}\n")
                f.write(f"Hot-Flip Detected:   {wm.get('hot_flip_detected', 'N/A')}\n")
                f.write(f"Migrations:          {wm.get('migrations', 'N/A')}\n")
                f.write("\n")
            
            # Per-user breakdown for best scheduler
            best_sched = None
            best_fairness = 0
            for sched in SCHEDULERS:
                res = trace_results.get(sched, {})
                if res.get("success"):
                    m = res.get("metrics", {})
                    fair = m.get("latency_fairness", m.get("latency_fairness_calc", 0))
                    if isinstance(fair, float) and fair > best_fairness:
                        best_fairness = fair
                        best_sched = sched
            
            if best_sched:
                f.write(f"BEST SCHEDULER FOR LATENCY FAIRNESS: {best_sched.upper()} ({best_fairness:.4f})\n")
                f.write("-" * 40 + "\n")
                
                user_data = trace_results[best_sched].get("user_data", [])
                if user_data:
                    f.write(f"{'User':<8} {'Completed':<12} {'Avg Latency':<14} {'Throughput':<16}\n")
                    for u in user_data[:10]:  # Show top 10 users
                        f.write(f"{u['user_id']:<8} {u['completed']:<12} {u['avg_latency']*1000:.4f}ms      {u['throughput']/1e6:.2f} MB/s\n")
                    if len(user_data) > 10:
                        f.write(f"  ... and {len(user_data)-10} more users\n")
            
            f.write("\n")
    
    print(f"\nReport saved to: {report_path}")
    return report_path

def generate_json_results(all_results):
    """Save results as JSON for further processing."""
    json_path = os.path.join(RESULTS_DIR, f"final_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    
    # Convert to serializable format
    serializable = {}
    for trace_key, trace_results in all_results.items():
        serializable[trace_key] = {
            "trace_info": TRACES[trace_key],
            "results": {}
        }
        for sched, res in trace_results.items():
            if res.get("success"):
                serializable[trace_key]["results"][sched] = {
                    "metrics": res.get("metrics", {}),
                    "num_users": len(res.get("user_data", []))
                }
            else:
                serializable[trace_key]["results"][sched] = {"success": False}
    
    with open(json_path, 'w', encoding='utf-8') as f:
        json.dump(serializable, f, indent=2)
    
    print(f"JSON results saved to: {json_path}")
    return json_path

def main():
    print("=" * 70)
    print("SSD FAIRNESS SIMULATOR - FINAL TRACE ANALYSIS")
    print("=" * 70)
    print(f"\nProject directory: {PROJECT_DIR}")
    print(f"Simulator: {SIMULATOR}")
    
    # Check simulator exists
    if not os.path.exists(SIMULATOR):
        print(f"ERROR: Simulator not found at {SIMULATOR}")
        print("Please build the project first.")
        return 1
    
    ensure_dirs()
    
    # Run analysis on all traces
    all_results = {}
    for trace_key, trace_info in TRACES.items():
        trace_path = os.path.join(TRACES_DIR, trace_info['path'])
        if not os.path.exists(trace_path):
            print(f"\nWARNING: Trace not found: {trace_path}")
            continue
        
        all_results[trace_key] = analyze_trace(trace_key, trace_info)
    
    # Generate reports
    print("\n" + "=" * 70)
    print("GENERATING REPORTS")
    print("=" * 70)
    
    report_path = generate_report(all_results)
    json_path = generate_json_results(all_results)
    
    # Print summary
    print("\n" + "=" * 70)
    print("ANALYSIS COMPLETE")
    print("=" * 70)
    
    print("\nSUMMARY:")
    for trace_key, trace_results in all_results.items():
        print(f"\n{TRACES[trace_key]['name']}:")
        for sched in SCHEDULERS:
            res = trace_results.get(sched, {})
            if res.get("success"):
                m = res.get("metrics", {})
                lat = m.get("latency_fairness", m.get("latency_fairness_calc", "N/A"))
                lat_str = f"{lat:.4f}" if isinstance(lat, float) else str(lat)
                print(f"  {sched.upper()}: Latency Fairness = {lat_str}")
            else:
                print(f"  {sched.upper()}: FAILED")
    
    print(f"\nResults saved to: {RESULTS_DIR}")
    return 0

if __name__ == "__main__":
    sys.exit(main())

