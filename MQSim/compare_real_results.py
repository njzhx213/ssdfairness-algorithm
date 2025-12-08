#!/usr/bin/env python3
"""Compare FLIN vs WEAR_AWARE with real block-level erase statistics"""

import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_results(xml_file):
    """Parse MQSim XML results file"""
    tree = ET.parse(xml_file)
    root = tree.getroot()
    
    results = {
        'flows': [],
        'block_manager': {},
        'tsu': {},
        'ftl': {}
    }
    
    # Parse flow results
    for flow in root.findall('.//Host.IO_Flow'):
        flow_data = {}
        for child in flow:
            if child.text:
                try:
                    flow_data[child.tag] = float(child.text)
                except:
                    flow_data[child.tag] = child.text
        if flow_data:
            results['flows'].append(flow_data)
    
    # Parse Block Manager results (real block-level stats)
    bm = root.find('.//SSDDevice.BlockManager')
    if bm is not None:
        for child in bm:
            if child.text:
                try:
                    results['block_manager'][child.tag] = float(child.text)
                except:
                    results['block_manager'][child.tag] = child.text
    
    # Parse FTL results
    ftl = root.find('.//SSDDevice.FTL')
    if ftl is not None:
        for attr_name in ['Total_GC_Executions', 'Issued_Flash_Erase_CMD']:
            if attr_name in ftl.attrib:
                results['ftl'][attr_name] = int(ftl.attrib[attr_name])
    
    return results

def plot_comparison():
    """Generate comparison charts"""
    flin = parse_results('Results_FLIN_Real.xml')
    wear = parse_results('Results_WEAR_AWARE_HotCold.xml')
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('FLIN vs WEAR_AWARE: Real Block-Level Wear Statistics\n(1.34M Requests, 85% Initial Occupancy)', 
                 fontsize=14, fontweight='bold')
    
    # Color scheme
    flin_color = '#3498db'  # Blue
    wear_color = '#e74c3c'  # Red
    
    # 1. Block-Level Erase Statistics
    ax1 = axes[0, 0]
    metrics = ['Total_Block_Erases', 'Max_Block_Erase_Count', 'Mean_Block_Erase_Count']
    labels = ['Total Erases\n(÷10000)', 'Max Erase\nCount', 'Mean Erase\nCount']
    flin_vals = [
        flin['block_manager'].get(metrics[0], 0) / 10000,
        flin['block_manager'].get(metrics[1], 0),
        flin['block_manager'].get(metrics[2], 0)
    ]
    wear_vals = [
        wear['block_manager'].get(metrics[0], 0) / 10000,
        wear['block_manager'].get(metrics[1], 0),
        wear['block_manager'].get(metrics[2], 0)
    ]
    
    x = np.arange(len(labels))
    width = 0.35
    bars1 = ax1.bar(x - width/2, flin_vals, width, label='FLIN', color=flin_color, edgecolor='black')
    bars2 = ax1.bar(x + width/2, wear_vals, width, label='WEAR_AWARE', color=wear_color, edgecolor='black')
    ax1.set_ylabel('Count', fontsize=11)
    ax1.set_title('Block-Level Erase Statistics', fontsize=12, fontweight='bold')
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.legend()
    ax1.grid(axis='y', alpha=0.3)
    
    # 2. Erase Distribution Uniformity
    ax2 = axes[0, 1]
    flin_cv = flin['block_manager'].get('Erase_CV_Percent', 0)
    wear_cv = wear['block_manager'].get('Erase_CV_Percent', 0)
    flin_std = flin['block_manager'].get('Erase_StdDev', 0)
    wear_std = wear['block_manager'].get('Erase_StdDev', 0)
    
    metrics = ['CV (%)', 'StdDev']
    flin_vals = [flin_cv, flin_std]
    wear_vals = [wear_cv, wear_std]
    
    x = np.arange(len(metrics))
    bars1 = ax2.bar(x - width/2, flin_vals, width, label='FLIN', color=flin_color, edgecolor='black')
    bars2 = ax2.bar(x + width/2, wear_vals, width, label='WEAR_AWARE', color=wear_color, edgecolor='black')
    ax2.set_ylabel('Value', fontsize=11)
    ax2.set_title('Wear Distribution Uniformity\n(Lower = More Uniform)', fontsize=12, fontweight='bold')
    ax2.set_xticks(x)
    ax2.set_xticklabels(metrics)
    ax2.legend()
    ax2.grid(axis='y', alpha=0.3)
    
    for bar, val in zip(bars1, flin_vals):
        ax2.annotate(f'{val:.1f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    for bar, val in zip(bars2, wear_vals):
        ax2.annotate(f'{val:.1f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    
    # 3. Response Time
    ax3 = axes[1, 0]
    flin_rt = flin['flows'][0].get('Device_Response_Time', 0) if flin['flows'] else 0
    wear_rt = wear['flows'][0].get('Device_Response_Time', 0) if wear['flows'] else 0
    
    bars = ax3.bar(['FLIN', 'WEAR_AWARE'], [flin_rt, wear_rt], 
                   color=[flin_color, wear_color], edgecolor='black', width=0.5)
    ax3.set_ylabel('Response Time (μs)', fontsize=11)
    ax3.set_title('Device Response Time', fontsize=12, fontweight='bold')
    ax3.grid(axis='y', alpha=0.3)
    
    for bar, val in zip(bars, [flin_rt, wear_rt]):
        ax3.annotate(f'{val:.0f}', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    # 4. GC Executions
    ax4 = axes[1, 1]
    flin_gc = flin['ftl'].get('Total_GC_Executions', 0) / 1000
    wear_gc = wear['ftl'].get('Total_GC_Executions', 0) / 1000
    
    bars = ax4.bar(['FLIN', 'WEAR_AWARE'], [flin_gc, wear_gc], 
                   color=[flin_color, wear_color], edgecolor='black', width=0.5)
    ax4.set_ylabel('GC Executions (×1000)', fontsize=11)
    ax4.set_title('Garbage Collection Executions', fontsize=12, fontweight='bold')
    ax4.grid(axis='y', alpha=0.3)
    
    for bar, val in zip(bars, [flin_gc, wear_gc]):
        ax4.annotate(f'{val:.1f}K', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig('comparison_real_chart.png', dpi=150, bbox_inches='tight')
    print("Chart saved to comparison_real_chart.png")
    
    # Print summary
    print("\n" + "="*70)
    print("         REAL BLOCK-LEVEL WEAR COMPARISON (1.34M Requests)")
    print("="*70)
    
    print("\n📊 Block Manager Statistics (Real FTL-Level):")
    print(f"  {'Metric':<30} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print(f"  {'-'*60}")
    for m in ['Total_Block_Erases', 'Max_Block_Erase_Count', 'Min_Block_Erase_Count', 
              'Mean_Block_Erase_Count', 'Erase_StdDev', 'Erase_CV_Percent']:
        f_val = flin['block_manager'].get(m, 0)
        w_val = wear['block_manager'].get(m, 0)
        print(f"  {m:<30} {f_val:>15.2f} {w_val:>15.2f}")
    
    print("\n⏱️ Performance:")
    print(f"  {'Metric':<30} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print(f"  {'-'*60}")
    print(f"  {'Response Time (μs)':<30} {flin_rt:>15.0f} {wear_rt:>15.0f}")
    
    print("\n🔧 FTL Statistics:")
    print(f"  {'Metric':<30} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print(f"  {'-'*60}")
    for m in ['Total_GC_Executions', 'Issued_Flash_Erase_CMD']:
        f_val = flin['ftl'].get(m, 0)
        w_val = wear['ftl'].get(m, 0)
        print(f"  {m:<30} {f_val:>15} {w_val:>15}")
    
    print("\n" + "="*70)
    
    # Analysis
    print("\n📈 ANALYSIS:")
    flin_cv = flin['block_manager'].get('Erase_CV_Percent', 0)
    wear_cv = wear['block_manager'].get('Erase_CV_Percent', 0)
    if flin_cv > 0 and wear_cv > 0:
        diff = ((wear_cv - flin_cv) / flin_cv * 100)
        if diff > 0:
            print(f"  ⚠️ WEAR_AWARE has {diff:.1f}% HIGHER wear variation than FLIN")
            print(f"     This indicates the hot/cold classification threshold needs tuning")
        else:
            print(f"  ✅ WEAR_AWARE reduces wear variation by {-diff:.1f}%")

if __name__ == '__main__':
    plot_comparison()

