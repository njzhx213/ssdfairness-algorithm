#!/usr/bin/env python3
"""
Generate comparison charts for PPT presentation.
Compares RR, DRR, QFQ, FLIN, and WEAR schedulers.
"""

import os
import re
import matplotlib.pyplot as plt
import numpy as np

# Results directory
RESULTS_DIR = "results/ppt_comparison"
OUTPUT_DIR = "results/ppt_charts"

# Schedulers and traces
SCHEDULERS = ["rr", "drr", "qfq", "flin", "wear"]
SCHEDULER_LABELS = ["RR", "DRR", "QFQ", "FLIN", "WEAR"]
TRACES = ["ssdtrace", "baleen_r1"]
TRACE_LABELS = ["SSDTRACE-00", "Baleen Region1"]

# Colors for each scheduler
COLORS = {
    "rr": "#3498db",      # Blue
    "drr": "#2ecc71",     # Green
    "qfq": "#9b59b6",     # Purple
    "flin": "#e74c3c",    # Red
    "wear": "#f39c12"     # Orange
}

def parse_output_file(filepath):
    """Parse simulation output file to extract metrics."""
    metrics = {}
    try:
        with open(filepath, 'r') as f:
            content = f.read()
            
            # Fairness indices
            match = re.search(r'Fairness Index \(combined\): ([\d.]+)', content)
            if match:
                metrics['fairness_combined'] = float(match.group(1))
            
            match = re.search(r'Fairness Index \(throughput\): ([\d.]+)', content)
            if match:
                metrics['fairness_throughput'] = float(match.group(1))
                
            match = re.search(r'Fairness Index \(latency\): ([\d.]+)', content)
            if match:
                metrics['fairness_latency'] = float(match.group(1))
            
            # Performance metrics
            match = re.search(r'Throughput \(MB/s\): ([\d.]+)', content)
            if match:
                metrics['throughput'] = float(match.group(1))
                
            match = re.search(r'Average latency \(s\): ([\d.]+)', content)
            if match:
                metrics['avg_latency'] = float(match.group(1)) * 1000  # Convert to ms
            
            # Wear metrics
            match = re.search(r'Total erases: (\d+)', content)
            if match:
                metrics['total_erases'] = int(match.group(1))
                
            match = re.search(r'Wear CV: ([\d.]+)', content)
            if match:
                metrics['wear_cv'] = float(match.group(1))
                
            match = re.search(r'Est\. remaining lifetime: ([\d.]+)', content)
            if match:
                metrics['lifetime'] = float(match.group(1))
                
            match = re.search(r'Max erase count: (\d+)', content)
            if match:
                metrics['max_erase'] = int(match.group(1))
                
            match = re.search(r'Min erase count: (\d+)', content)
            if match:
                metrics['min_erase'] = int(match.group(1))
            
            # Slowdown fairness metrics (FLIN/WEAR only)
            match = re.search(r'Slowdown Fairness \(min/max\): ([\d.]+)', content)
            if match:
                metrics['slowdown_fairness'] = float(match.group(1))
                
            match = re.search(r'Min slowdown: ([\d.]+)', content)
            if match:
                metrics['min_slowdown'] = float(match.group(1))
                
            match = re.search(r'Max slowdown: ([\d.]+)', content)
            if match:
                metrics['max_slowdown'] = float(match.group(1))
                
    except Exception as e:
        print(f"Error parsing {filepath}: {e}")
    
    return metrics

def collect_all_data():
    """Collect data from all output files."""
    data = {}
    for trace in TRACES:
        data[trace] = {}
        for sched in SCHEDULERS:
            filepath = os.path.join(RESULTS_DIR, f"{trace}_{sched}_output.txt")
            if os.path.exists(filepath):
                data[trace][sched] = parse_output_file(filepath)
            else:
                print(f"Warning: {filepath} not found")
                data[trace][sched] = {}
    return data

def create_bar_chart(data, metric, title, ylabel, filename, higher_is_better=True):
    """Create a grouped bar chart comparing schedulers across traces."""
    fig, ax = plt.subplots(figsize=(10, 6))
    
    x = np.arange(len(TRACES))
    width = 0.15
    
    for i, (sched, label) in enumerate(zip(SCHEDULERS, SCHEDULER_LABELS)):
        values = []
        for trace in TRACES:
            val = data[trace].get(sched, {}).get(metric, 0)
            values.append(val)
        
        offset = (i - len(SCHEDULERS)/2 + 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=COLORS[sched])
        
        # Add value labels on bars
        for bar, val in zip(bars, values):
            if val > 0:
                ax.annotate(f'{val:.2f}' if val < 100 else f'{val:.0f}',
                           xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                           xytext=(0, 3), textcoords="offset points",
                           ha='center', va='bottom', fontsize=8)
    
    ax.set_xlabel('Workload', fontsize=12)
    ax.set_ylabel(ylabel, fontsize=12)
    ax.set_title(title, fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend(loc='upper right')
    ax.grid(axis='y', alpha=0.3)
    
    # Add indicator for which direction is better
    if higher_is_better:
        ax.annotate('↑ Higher is better', xy=(0.02, 0.98), xycoords='axes fraction',
                   fontsize=9, color='green', va='top')
    else:
        ax.annotate('↓ Lower is better', xy=(0.02, 0.98), xycoords='axes fraction',
                   fontsize=9, color='green', va='top')
    
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, filename), dpi=150, bbox_inches='tight')
    plt.close()
    print(f"Saved: {filename}")

def create_latency_comparison(data):
    """Create latency comparison chart."""
    fig, ax = plt.subplots(figsize=(10, 6))
    
    x = np.arange(len(TRACES))
    width = 0.15
    
    for i, (sched, label) in enumerate(zip(SCHEDULERS, SCHEDULER_LABELS)):
        values = []
        for trace in TRACES:
            val = data[trace].get(sched, {}).get('avg_latency', 0)
            values.append(val)
        
        offset = (i - len(SCHEDULERS)/2 + 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=COLORS[sched])
        
        for bar, val in zip(bars, values):
            if val > 0:
                ax.annotate(f'{val:.2f}',
                           xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                           xytext=(0, 3), textcoords="offset points",
                           ha='center', va='bottom', fontsize=8)
    
    ax.set_xlabel('Workload', fontsize=12)
    ax.set_ylabel('Average Latency (ms)', fontsize=12)
    ax.set_title('Average Latency Comparison', fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend(loc='upper right')
    ax.grid(axis='y', alpha=0.3)
    ax.annotate('↓ Lower is better', xy=(0.02, 0.98), xycoords='axes fraction',
               fontsize=9, color='green', va='top')
    
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, 'latency_comparison.png'), dpi=150, bbox_inches='tight')
    plt.close()
    print("Saved: latency_comparison.png")

def create_wear_comparison(data):
    """Create wear leveling comparison chart."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    
    # Chart 1: Wear CV
    ax = axes[0]
    x = np.arange(len(TRACES))
    width = 0.15
    
    for i, (sched, label) in enumerate(zip(SCHEDULERS, SCHEDULER_LABELS)):
        values = []
        for trace in TRACES:
            val = data[trace].get(sched, {}).get('wear_cv', 0)
            values.append(val)
        
        offset = (i - len(SCHEDULERS)/2 + 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=COLORS[sched])
        
        for bar, val in zip(bars, values):
            if val > 0:
                ax.annotate(f'{val:.3f}',
                           xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                           xytext=(0, 3), textcoords="offset points",
                           ha='center', va='bottom', fontsize=8)
    
    ax.set_xlabel('Workload', fontsize=12)
    ax.set_ylabel('Coefficient of Variation', fontsize=12)
    ax.set_title('Wear Distribution (CV)', fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend(loc='upper right')
    ax.grid(axis='y', alpha=0.3)
    ax.annotate('↓ Lower is better (more uniform)', xy=(0.02, 0.98), xycoords='axes fraction',
               fontsize=9, color='green', va='top')
    
    # Chart 2: Max Erase Count
    ax = axes[1]
    
    for i, (sched, label) in enumerate(zip(SCHEDULERS, SCHEDULER_LABELS)):
        values = []
        for trace in TRACES:
            val = data[trace].get(sched, {}).get('max_erase', 0)
            values.append(val)
        
        offset = (i - len(SCHEDULERS)/2 + 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=COLORS[sched])
        
        for bar, val in zip(bars, values):
            if val > 0:
                ax.annotate(f'{val}',
                           xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                           xytext=(0, 3), textcoords="offset points",
                           ha='center', va='bottom', fontsize=8)
    
    ax.set_xlabel('Workload', fontsize=12)
    ax.set_ylabel('Max Erase Count', fontsize=12)
    ax.set_title('Maximum Block Erase Count', fontsize=14, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend(loc='upper right')
    ax.grid(axis='y', alpha=0.3)
    ax.annotate('↓ Lower is better (longer lifetime)', xy=(0.02, 0.98), xycoords='axes fraction',
               fontsize=9, color='green', va='top')
    
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, 'wear_comparison.png'), dpi=150, bbox_inches='tight')
    plt.close()
    print("Saved: wear_comparison.png")

def create_summary_table(data):
    """Create a summary table as text file."""
    lines = []
    lines.append("=" * 100)
    lines.append("SCHEDULER COMPARISON SUMMARY")
    lines.append("=" * 100)
    
    for trace, trace_label in zip(TRACES, TRACE_LABELS):
        lines.append(f"\n{'='*50}")
        lines.append(f"  {trace_label}")
        lines.append(f"{'='*50}")
        lines.append(f"\n{'Scheduler':<10} {'Throughput':>12} {'Latency':>12} {'Jain Fair':>12} {'Slowdown':>12} {'Wear CV':>12} {'Max Erase':>12}")
        lines.append(f"{'':^10} {'(MB/s)':>12} {'(ms)':>12} {'(combined)':>12} {'Fairness':>12} {'':>12} {'':>12}")
        lines.append("-" * 85)
        
        for sched, label in zip(SCHEDULERS, SCHEDULER_LABELS):
            d = data[trace].get(sched, {})
            throughput = d.get('throughput', 0)
            latency = d.get('avg_latency', 0)
            fairness = d.get('fairness_combined', 0)
            slowdown_fair = d.get('slowdown_fairness', 0)
            wear_cv = d.get('wear_cv', 0)
            max_erase = d.get('max_erase', 0)
            
            sd_str = f"{slowdown_fair:.4f}" if slowdown_fair > 0 else "N/A"
            lines.append(f"{label:<10} {throughput:>12.2f} {latency:>12.2f} {fairness:>12.4f} {sd_str:>12} {wear_cv:>12.4f} {max_erase:>12}")
    
    lines.append("\n" + "=" * 100)
    lines.append("KEY FINDINGS:")
    lines.append("=" * 100)
    
    # Find best performers
    for trace, trace_label in zip(TRACES, TRACE_LABELS):
        lines.append(f"\n{trace_label}:")
        
        # Best latency
        best_lat = min(SCHEDULERS, key=lambda s: data[trace].get(s, {}).get('avg_latency', float('inf')))
        best_lat_val = data[trace].get(best_lat, {}).get('avg_latency', 0)
        lines.append(f"  - Best Latency: {best_lat.upper()} ({best_lat_val:.2f} ms)")
        
        # Best fairness
        best_fair = max(SCHEDULERS, key=lambda s: data[trace].get(s, {}).get('fairness_combined', 0))
        best_fair_val = data[trace].get(best_fair, {}).get('fairness_combined', 0)
        lines.append(f"  - Best Fairness: {best_fair.upper()} ({best_fair_val:.4f})")
        
        # Best wear
        best_wear = min(SCHEDULERS, key=lambda s: data[trace].get(s, {}).get('wear_cv', float('inf')) if data[trace].get(s, {}).get('wear_cv', 0) > 0 else float('inf'))
        best_wear_val = data[trace].get(best_wear, {}).get('wear_cv', 0)
        lines.append(f"  - Best Wear CV: {best_wear.upper()} ({best_wear_val:.4f})")
    
    summary_path = os.path.join(OUTPUT_DIR, 'summary.txt')
    with open(summary_path, 'w') as f:
        f.write('\n'.join(lines))
    print(f"Saved: summary.txt")

def create_slowdown_fairness_chart(data):
    """Create slowdown fairness comparison chart (FLIN's key metric)."""
    fig, axes = plt.subplots(1, 2, figsize=(14, 5))
    
    # Only FLIN and WEAR have slowdown data
    compare_scheds = ["flin", "wear"]
    compare_labels = ["FLIN", "WEAR"]
    compare_colors = [COLORS["flin"], COLORS["wear"]]
    
    x = np.arange(len(TRACES))
    width = 0.35
    
    # Chart 1: Slowdown Fairness (min/max ratio)
    ax = axes[0]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('slowdown_fairness', 0) for trace in TRACES]
        offset = (i - 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            if val > 0:
                ax.annotate(f'{val:.4f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                           xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    ax.set_ylabel('Slowdown Fairness (min/max)', fontsize=11)
    ax.set_title('Slowdown Fairness\n(Higher = More Fair)', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    ax.annotate('↑ Higher is better', xy=(0.02, 0.98), xycoords='axes fraction',
               fontsize=9, color='green', va='top')
    
    # Chart 2: Max Slowdown (lower = better)
    ax = axes[1]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('max_slowdown', 0) for trace in TRACES]
        offset = (i - 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            if val > 0:
                ax.annotate(f'{val:.1f}x', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                           xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    ax.set_ylabel('Max Slowdown', fontsize=11)
    ax.set_title('Maximum Tenant Slowdown\n(Lower = Better)', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    ax.annotate('↓ Lower is better', xy=(0.02, 0.98), xycoords='axes fraction',
               fontsize=9, color='green', va='top')
    
    plt.suptitle('Slowdown Fairness Comparison (FLIN\'s Key Metric)', fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, 'slowdown_fairness.png'), dpi=150, bbox_inches='tight')
    plt.close()
    print("Saved: slowdown_fairness.png")

def create_flin_vs_others_chart(data):
    """Create a chart specifically comparing FLIN against RR/DRR."""
    fig, axes = plt.subplots(1, 3, figsize=(15, 5))
    
    # Focus schedulers for this comparison
    compare_scheds = ["rr", "drr", "flin"]
    compare_labels = ["RR", "DRR", "FLIN"]
    compare_colors = [COLORS["rr"], COLORS["drr"], COLORS["flin"]]
    
    x = np.arange(len(TRACES))
    width = 0.25
    
    # Chart 1: Latency
    ax = axes[0]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('avg_latency', 0) for trace in TRACES]
        offset = (i - 1) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            ax.annotate(f'{val:.2f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                       xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    
    ax.set_ylabel('Latency (ms)', fontsize=11)
    ax.set_title('Average Latency', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # Chart 2: Latency Fairness
    ax = axes[1]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('fairness_latency', 0) for trace in TRACES]
        offset = (i - 1) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            ax.annotate(f'{val:.3f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                       xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    
    ax.set_ylabel('Jain\'s Fairness Index', fontsize=11)
    ax.set_title('Latency Fairness', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # Chart 3: Combined Fairness
    ax = axes[2]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('fairness_combined', 0) for trace in TRACES]
        offset = (i - 1) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            ax.annotate(f'{val:.3f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                       xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    
    ax.set_ylabel('Jain\'s Fairness Index', fontsize=11)
    ax.set_title('Combined Fairness', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    plt.suptitle('Why FLIN? - Performance Comparison with Traditional Schedulers', fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, 'flin_vs_others.png'), dpi=150, bbox_inches='tight')
    plt.close()
    print("Saved: flin_vs_others.png")

def create_wear_vs_flin_chart(data):
    """Create a chart comparing WEAR vs FLIN (before/after wear leveling)."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    
    compare_scheds = ["flin", "wear"]
    compare_labels = ["FLIN (Before)", "WEAR (After)"]
    compare_colors = [COLORS["flin"], COLORS["wear"]]
    
    x = np.arange(len(TRACES))
    width = 0.35
    
    # Chart 1: Wear CV
    ax = axes[0]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('wear_cv', 0) for trace in TRACES]
        offset = (i - 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            ax.annotate(f'{val:.3f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                       xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    ax.set_ylabel('Coefficient of Variation', fontsize=11)
    ax.set_title('Wear Distribution (Lower = More Uniform)', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    # Chart 2: Max Erase
    ax = axes[1]
    for i, (sched, label, color) in enumerate(zip(compare_scheds, compare_labels, compare_colors)):
        values = [data[trace].get(sched, {}).get('max_erase', 0) for trace in TRACES]
        offset = (i - 0.5) * width
        bars = ax.bar(x + offset, values, width, label=label, color=color)
        for bar, val in zip(bars, values):
            ax.annotate(f'{val}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                       xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    ax.set_ylabel('Max Erase Count', fontsize=11)
    ax.set_title('Maximum Block Wear (Lower = Longer Lifetime)', fontsize=12, fontweight='bold')
    ax.set_xticks(x)
    ax.set_xticklabels(TRACE_LABELS)
    ax.legend()
    ax.grid(axis='y', alpha=0.3)
    
    plt.suptitle('FLIN → WEAR: Wear Leveling Improvement', fontsize=14, fontweight='bold', y=1.02)
    plt.tight_layout()
    plt.savefig(os.path.join(OUTPUT_DIR, 'wear_vs_flin.png'), dpi=150, bbox_inches='tight')
    plt.close()
    print("Saved: wear_vs_flin.png")

def main():
    # Create output directory
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # Collect all data
    print("Collecting data...")
    data = collect_all_data()
    
    # Print raw data for debugging
    print("\nRaw data:")
    for trace in TRACES:
        print(f"\n{trace}:")
        for sched in SCHEDULERS:
            print(f"  {sched}: {data[trace].get(sched, {})}")
    
    # Generate charts
    print("\nGenerating charts...")
    
    # 1. Fairness comparison
    create_bar_chart(data, 'fairness_combined', 'Combined Fairness Index Comparison', 
                    'Jain\'s Fairness Index', 'fairness_comparison.png', higher_is_better=True)
    
    # 2. Latency comparison
    create_latency_comparison(data)
    
    # 3. Throughput comparison
    create_bar_chart(data, 'throughput', 'Throughput Comparison',
                    'Throughput (MB/s)', 'throughput_comparison.png', higher_is_better=True)
    
    # 4. Wear comparison
    create_wear_comparison(data)
    
    # 5. FLIN vs traditional schedulers
    create_flin_vs_others_chart(data)
    
    # 6. WEAR vs FLIN (before/after)
    create_wear_vs_flin_chart(data)
    
    # 7. Slowdown fairness (FLIN's key metric)
    create_slowdown_fairness_chart(data)
    
    # 8. Summary table
    create_summary_table(data)
    
    print(f"\nAll charts saved to: {OUTPUT_DIR}/")
    print("Done!")

if __name__ == "__main__":
    main()

