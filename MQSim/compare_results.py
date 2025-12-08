#!/usr/bin/env python3
"""Compare FLIN vs WEAR_AWARE simulation results"""

import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_results(xml_file):
    """Parse MQSim XML results file"""
    tree = ET.parse(xml_file)
    root = tree.getroot()
    
    results = {
        'flows': [],
        'tsu': {},
        'streams': []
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
    
    # Parse IO Stream results
    for stream in root.findall('.//SSDDevice.IO_Stream'):
        stream_data = {}
        for child in stream:
            if child.text:
                try:
                    stream_data[child.tag] = float(child.text)
                except:
                    stream_data[child.tag] = child.text
        if stream_data:
            results['streams'].append(stream_data)
    
    # Parse TSU results - look for any TSU element
    for tsu_name in ['SSDDevice.TSU_FLIN', 'SSDDevice.TSU_WearAware', 'SSDDevice.TSU_WEAR_AWARE', 'SSDDevice.TSU']:
        tsu = root.find(f'.//{tsu_name}')
        if tsu is not None:
            for child in tsu:
                if child.text:
                    try:
                        results['tsu'][child.tag] = float(child.text)
                    except:
                        results['tsu'][child.tag] = child.text
            break
    
    return results

def plot_comparison():
    """Generate comparison charts"""
    flin = parse_results('Results_FLIN.xml')
    wear = parse_results('Results_WEAR_AWARE.xml')
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('FLIN vs WEAR_AWARE Scheduling Comparison', fontsize=16, fontweight='bold')
    
    # Color scheme
    flin_color = '#2ecc71'  # Green
    wear_color = '#e74c3c'  # Red
    
    # 1. Response Time Comparison
    ax1 = axes[0, 0]
    flows = ['Flow 0\n(Hot Data)', 'Flow 1\n(Cold Data)']
    flin_rt = [f.get('Device_Response_Time', 0) for f in flin['flows']]
    wear_rt = [f.get('Device_Response_Time', 0) for f in wear['flows']]
    
    x = np.arange(len(flows))
    width = 0.35
    bars1 = ax1.bar(x - width/2, flin_rt, width, label='FLIN', color=flin_color, edgecolor='black')
    bars2 = ax1.bar(x + width/2, wear_rt, width, label='WEAR_AWARE', color=wear_color, edgecolor='black')
    ax1.set_ylabel('Response Time (μs)', fontsize=11)
    ax1.set_title('Device Response Time', fontsize=12, fontweight='bold')
    ax1.set_xticks(x)
    ax1.set_xticklabels(flows)
    ax1.legend()
    ax1.grid(axis='y', alpha=0.3)
    
    # Add value labels
    for bar in bars1 + bars2:
        height = bar.get_height()
        ax1.annotate(f'{height:.0f}', xy=(bar.get_x() + bar.get_width()/2, height),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    
    # 2. Write Transaction Waiting Time
    ax2 = axes[0, 1]
    flin_wait = [s.get('Average_Write_Transaction_Waiting_Time', 0) for s in flin['streams']]
    wear_wait = [s.get('Average_Write_Transaction_Waiting_Time', 0) for s in wear['streams']]
    
    bars1 = ax2.bar(x - width/2, flin_wait, width, label='FLIN', color=flin_color, edgecolor='black')
    bars2 = ax2.bar(x + width/2, wear_wait, width, label='WEAR_AWARE', color=wear_color, edgecolor='black')
    ax2.set_ylabel('Waiting Time (ns)', fontsize=11)
    ax2.set_title('Average Write Transaction Waiting Time', fontsize=12, fontweight='bold')
    ax2.set_xticks(x)
    ax2.set_xticklabels(flows)
    ax2.legend()
    ax2.grid(axis='y', alpha=0.3)
    
    for bar in bars1 + bars2:
        height = bar.get_height()
        ax2.annotate(f'{height:.0f}', xy=(bar.get_x() + bar.get_width()/2, height),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=9)
    
    # 3. Wear Distribution Metrics
    ax3 = axes[1, 0]
    wear_metrics = ['Total_Erase_Count', 'Max_Erase_Count', 'Min_Erase_Count', 'Erase_Count_Spread']
    labels = ['Total\nErase', 'Max\nErase', 'Min\nErase', 'Erase\nSpread']
    flin_wear = [flin['tsu'].get(m, 0) for m in wear_metrics]
    wear_wear = [wear['tsu'].get(m, 0) for m in wear_metrics]
    
    x3 = np.arange(len(labels))
    bars1 = ax3.bar(x3 - width/2, flin_wear, width, label='FLIN', color=flin_color, edgecolor='black')
    bars2 = ax3.bar(x3 + width/2, wear_wear, width, label='WEAR_AWARE', color=wear_color, edgecolor='black')
    ax3.set_ylabel('Count', fontsize=11)
    ax3.set_title('Wear Distribution Metrics', fontsize=12, fontweight='bold')
    ax3.set_xticks(x3)
    ax3.set_xticklabels(labels)
    ax3.legend()
    ax3.grid(axis='y', alpha=0.3)
    
    for bar in bars1 + bars2:
        height = bar.get_height()
        if height > 0:
            ax3.annotate(f'{height:.0f}', xy=(bar.get_x() + bar.get_width()/2, height),
                        xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=8)
    
    # 4. Wear CV Comparison
    ax4 = axes[1, 1]
    flin_cv = flin['tsu'].get('Wear_Distribution_CV', 0)
    wear_cv = wear['tsu'].get('Wear_Distribution_CV', 0)
    
    bars = ax4.bar(['FLIN', 'WEAR_AWARE'], [flin_cv, wear_cv], 
                   color=[flin_color, wear_color], edgecolor='black', width=0.5)
    ax4.set_ylabel('Coefficient of Variation (%)', fontsize=11)
    ax4.set_title('Wear Distribution CV\n(Lower = More Uniform Wear)', fontsize=12, fontweight='bold')
    ax4.grid(axis='y', alpha=0.3)
    
    # Add value labels
    for bar, val in zip(bars, [flin_cv, wear_cv]):
        ax4.annotate(f'{val:.2f}%', xy=(bar.get_x() + bar.get_width()/2, bar.get_height()),
                    xytext=(0, 3), textcoords="offset points", ha='center', va='bottom', fontsize=12, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig('comparison_chart.png', dpi=150, bbox_inches='tight')
    print("Chart saved to comparison_chart.png")
    
    # Print summary
    print("\n" + "="*65)
    print("                    COMPARISON SUMMARY")
    print("="*65)
    
    print("\n📊 Response Time (μs):")
    print(f"  {'Flow':<20} {'FLIN':>12} {'WEAR_AWARE':>12} {'Diff':>10}")
    print(f"  {'-'*54}")
    for i, (f_rt, w_rt) in enumerate(zip(flin_rt, wear_rt)):
        diff = ((w_rt - f_rt) / f_rt * 100) if f_rt > 0 else 0
        name = 'Flow 0 (Hot)' if i == 0 else 'Flow 1 (Cold)'
        print(f"  {name:<20} {f_rt:>12.0f} {w_rt:>12.0f} {diff:>+9.1f}%")
    
    print("\n⏱️ Write Transaction Waiting Time (ns):")
    print(f"  {'Flow':<20} {'FLIN':>12} {'WEAR_AWARE':>12} {'Diff':>10}")
    print(f"  {'-'*54}")
    for i, (f_wt, w_wt) in enumerate(zip(flin_wait, wear_wait)):
        diff = ((w_wt - f_wt) / f_wt * 100) if f_wt > 0 else 0
        name = 'Flow 0 (Hot)' if i == 0 else 'Flow 1 (Cold)'
        print(f"  {name:<20} {f_wt:>12.0f} {w_wt:>12.0f} {diff:>+9.1f}%")
    
    print("\n🔧 Wear Metrics:")
    print(f"  {'Metric':<25} {'FLIN':>12} {'WEAR_AWARE':>12}")
    print(f"  {'-'*49}")
    all_wear_metrics = ['Total_Erase_Count', 'Max_Erase_Count', 'Min_Erase_Count', 
                        'Erase_Count_Spread', 'Wear_Distribution_CV']
    for m in all_wear_metrics:
        f_val = flin['tsu'].get(m, 0)
        w_val = wear['tsu'].get(m, 0)
        print(f"  {m:<25} {f_val:>12.2f} {w_val:>12.2f}")
    
    print("\n" + "="*65)
    
    # Analysis
    print("\n📈 ANALYSIS:")
    if flin_cv > 0 and wear_cv > 0:
        cv_improvement = ((flin_cv - wear_cv) / flin_cv * 100)
        if cv_improvement > 0:
            print(f"  ✅ WEAR_AWARE reduces wear variation by {cv_improvement:.1f}%")
        else:
            print(f"  ⚠️ FLIN has {-cv_improvement:.1f}% lower wear variation")
    
    flin_spread = flin['tsu'].get('Erase_Count_Spread', 0)
    wear_spread = wear['tsu'].get('Erase_Count_Spread', 0)
    if flin_spread > 0 and wear_spread > 0:
        spread_improvement = ((flin_spread - wear_spread) / flin_spread * 100)
        if spread_improvement > 0:
            print(f"  ✅ WEAR_AWARE reduces erase count spread by {spread_improvement:.1f}%")
        else:
            print(f"  ⚠️ FLIN has {-spread_improvement:.1f}% lower erase spread")

if __name__ == '__main__':
    plot_comparison()
