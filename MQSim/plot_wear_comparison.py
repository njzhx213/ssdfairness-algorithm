#!/usr/bin/env python3
"""
Generate wear comparison charts for FLIN vs WEAR_AWARE schedulers.
Style similar to user's original simulator output.
"""

import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_wear_result(filepath):
    """Parse MQSim result XML file for wear statistics."""
    tree = ET.parse(filepath)
    root = tree.getroot()
    
    results = {}
    
    # Try TSU_FLIN
    tsu_flin = root.find('.//SSDDevice.TSU_FLIN')
    if tsu_flin is not None:
        results['scheduler'] = 'FLIN'
        results['total_erase'] = int(tsu_flin.findtext('Total_Erase_Count', '0'))
        results['max_erase'] = int(tsu_flin.findtext('Max_Erase_Count', '0'))
        results['min_erase'] = int(tsu_flin.findtext('Min_Erase_Count', '0'))
        results['spread'] = int(tsu_flin.findtext('Erase_Count_Spread', '0'))
        results['cv'] = float(tsu_flin.findtext('Wear_Distribution_CV', '0'))
    
    # Try TSU_WearAware
    tsu_wear = root.find('.//SSDDevice.TSU_WearAware')
    if tsu_wear is not None:
        results['scheduler'] = 'WEAR_AWARE'
        results['total_erase'] = int(tsu_wear.findtext('Total_Erase_Count', '0'))
        results['max_erase'] = int(tsu_wear.findtext('Max_Erase_Count', '0'))
        results['min_erase'] = int(tsu_wear.findtext('Min_Erase_Count', '0'))
        results['spread'] = int(tsu_wear.findtext('Erase_Count_Spread', '0'))
        results['cv'] = float(tsu_wear.findtext('Wear_Distribution_CV', '0'))
        results['avg_erase'] = float(tsu_wear.findtext('Avg_Erase_Count', '0'))
    
    # Get host flow stats
    flows = root.findall('.//Host.IO_Flow')
    response_times = []
    for flow in flows:
        rt = int(flow.findtext('Device_Response_Time', '0'))
        response_times.append(rt)
    
    if len(response_times) >= 2:
        results['slowdown_fairness'] = min(response_times) / max(response_times) if max(response_times) > 0 else 1.0
    else:
        results['slowdown_fairness'] = 1.0
    
    return results

def create_wear_chart(flin, wear, output_file='flin_vs_wear_wear_comparison.png'):
    """Create wear comparison chart similar to user's original style."""
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('FLIN vs WEAR: MQSim Comparison\n(Multi-Flow Synthetic Workload)', 
                 fontsize=14, fontweight='bold')
    
    flin_color = '#E74C3C'  # Red
    wear_color = '#27AE60'  # Green
    
    labels = ['Multi-Flow\n(2x HIGH)']
    x = np.arange(len(labels))
    width = 0.35
    
    # Chart 1: Wear Distribution CV
    ax1 = axes[0, 0]
    flin_cv = [flin['cv']]
    wear_cv = [wear['cv']]
    
    bars1 = ax1.bar(x - width/2, flin_cv, width, label='FLIN (Before)', color=flin_color)
    bars2 = ax1.bar(x + width/2, wear_cv, width, label='WEAR (After)', color=wear_color)
    
    ax1.set_ylabel('Coefficient of Variation')
    ax1.set_title('Wear Distribution (CV)\n↓ Lower = More Uniform')
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.legend()
    
    for bar, val in zip(bars1, flin_cv):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2, f'{val:.3f}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    for bar, val in zip(bars2, wear_cv):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.2, f'{val:.3f}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    
    # Chart 2: Maximum Block Erase Count
    ax2 = axes[0, 1]
    flin_max = [flin['max_erase']]
    wear_max = [wear['max_erase']]
    
    bars1 = ax2.bar(x - width/2, flin_max, width, label='FLIN (Before)', color=flin_color)
    bars2 = ax2.bar(x + width/2, wear_max, width, label='WEAR (After)', color=wear_color)
    
    ax2.set_ylabel('Max Erase Count')
    ax2.set_title('Maximum Block Erase Count\n↓ Lower = Longer Lifetime')
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels)
    ax2.legend()
    
    for bar, val in zip(bars1, flin_max):
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1, f'{val}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    for bar, val in zip(bars2, wear_max):
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1, f'{val}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    
    # Chart 3: Erase Count Spread
    ax3 = axes[1, 0]
    flin_spread = [flin['spread']]
    wear_spread = [wear['spread']]
    
    bars1 = ax3.bar(x - width/2, flin_spread, width, label='FLIN (Before)', color=flin_color)
    bars2 = ax3.bar(x + width/2, wear_spread, width, label='WEAR (After)', color=wear_color)
    
    ax3.set_ylabel('Erase Count Range (Max - Min)')
    ax3.set_title('Erase Count Spread\n↓ Lower = More Balanced')
    ax3.set_xticks(x)
    ax3.set_xticklabels(labels)
    ax3.legend()
    
    for bar, val in zip(bars1, flin_spread):
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1, f'{val}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    for bar, val in zip(bars2, wear_spread):
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1, f'{val}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    
    # Chart 4: Slowdown Fairness
    ax4 = axes[1, 1]
    flin_fair = [flin['slowdown_fairness']]
    wear_fair = [wear['slowdown_fairness']]
    
    bars1 = ax4.bar(x - width/2, flin_fair, width, label='FLIN (Before)', color=flin_color)
    bars2 = ax4.bar(x + width/2, wear_fair, width, label='WEAR (After)', color=wear_color)
    
    ax4.set_ylabel('Slowdown Fairness (min/max)')
    ax4.set_title('Slowdown Fairness\n↑ Higher = Fairer')
    ax4.set_xticks(x)
    ax4.set_xticklabels(labels)
    ax4.set_ylim(0, 1.1)
    ax4.legend()
    
    for bar, val in zip(bars1, flin_fair):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    for bar, val in zip(bars2, wear_fair):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=11, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"Chart saved to {output_file}")
    
    # Print summary
    print("\n" + "="*70)
    print("FLIN vs WEAR_AWARE Wear Comparison Summary")
    print("="*70)
    print(f"{'Metric':<35} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print("-"*70)
    print(f"{'Wear Distribution CV':<35} {flin['cv']:>15.3f} {wear['cv']:>15.3f}")
    print(f"{'Max Erase Count':<35} {flin['max_erase']:>15} {wear['max_erase']:>15}")
    print(f"{'Min Erase Count':<35} {flin['min_erase']:>15} {wear['min_erase']:>15}")
    print(f"{'Erase Count Spread':<35} {flin['spread']:>15} {wear['spread']:>15}")
    print(f"{'Total Erase Count':<35} {flin['total_erase']:>15} {wear['total_erase']:>15}")
    print(f"{'Slowdown Fairness':<35} {flin['slowdown_fairness']:>15.4f} {wear['slowdown_fairness']:>15.4f}")
    print("="*70)
    
    # Calculate improvements
    print("\n" + "="*70)
    print("WEAR_AWARE Improvements over FLIN")
    print("="*70)
    if flin['cv'] > 0:
        cv_improvement = (flin['cv'] - wear['cv']) / flin['cv'] * 100
        print(f"Wear CV Reduction: {cv_improvement:.1f}%")
    if flin['max_erase'] > 0:
        max_improvement = (flin['max_erase'] - wear['max_erase']) / flin['max_erase'] * 100
        print(f"Max Erase Reduction: {max_improvement:.1f}%")
    if flin['spread'] > 0:
        spread_improvement = (flin['spread'] - wear['spread']) / flin['spread'] * 100
        print(f"Spread Reduction: {spread_improvement:.1f}%")
    print("="*70)

if __name__ == "__main__":
    print("Loading FLIN results...")
    flin = parse_wear_result('flin_final_result.xml')
    print(f"  Scheduler: {flin.get('scheduler', 'Unknown')}")
    print(f"  Total Erases: {flin.get('total_erase', 0)}")
    
    print("Loading WEAR_AWARE results...")
    wear = parse_wear_result('wear_final_result.xml')
    print(f"  Scheduler: {wear.get('scheduler', 'Unknown')}")
    print(f"  Total Erases: {wear.get('total_erase', 0)}")
    
    print("\nGenerating comparison chart...")
    create_wear_chart(flin, wear)


