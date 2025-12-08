#!/usr/bin/env python3
"""
Generate comparison charts for FLIN vs WEAR_AWARE schedulers (Multi-flow).
Similar style to the user's original simulator output.
"""

import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_multiflow_result(filepath):
    """Parse MQSim result XML file with multiple IO flows."""
    tree = ET.parse(filepath)
    root = tree.getroot()
    
    results = {'flows': []}
    
    # Parse all Host IO Flows
    io_flows = root.findall('.//Host.IO_Flow')
    for io_flow in io_flows:
        flow = {}
        flow['name'] = io_flow.findtext('Name', 'Unknown')
        flow['request_count'] = int(io_flow.findtext('Request_Count', '0'))
        flow['read_count'] = int(io_flow.findtext('Read_Request_Count', '0'))
        flow['write_count'] = int(io_flow.findtext('Write_Request_Count', '0'))
        flow['iops'] = float(io_flow.findtext('IOPS', '0'))
        flow['bandwidth'] = float(io_flow.findtext('Bandwidth', '0'))
        flow['avg_response_time'] = int(io_flow.findtext('Device_Response_Time', '0'))
        flow['min_response_time'] = int(io_flow.findtext('Min_Device_Response_Time', '0'))
        flow['max_response_time'] = int(io_flow.findtext('Max_Device_Response_Time', '0'))
        results['flows'].append(flow)
    
    # Parse IO Stream stats
    io_streams = root.findall('.//SSDDevice.IO_Stream')
    for i, stream in enumerate(io_streams):
        if i < len(results['flows']):
            results['flows'][i]['read_turnaround'] = int(stream.findtext('Average_Read_Transaction_Turnaround_Time', '0'))
            results['flows'][i]['read_waiting'] = int(stream.findtext('Average_Read_Transaction_Waiting_Time', '0'))
            results['flows'][i]['write_turnaround'] = int(stream.findtext('Average_Write_Transaction_Turnaround_Time', '0'))
            results['flows'][i]['write_waiting'] = int(stream.findtext('Average_Write_Transaction_Waiting_Time', '0'))
    
    # FTL stats
    ftl = root.find('.//SSDDevice.FTL')
    if ftl is not None:
        results['read_cmds'] = int(ftl.get('Issued_Flash_Read_CMD', '0'))
        results['write_cmds'] = int(ftl.get('Issued_Flash_Program_CMD', '0'))
        results['gc_executions'] = int(ftl.get('Total_GC_Executions', '0'))
        results['erase_cmds'] = int(ftl.get('Issued_Flash_Erase_CMD', '0'))
    
    # TSU stats
    tsu_flin = root.find('.//SSDDevice.TSU_FLIN')
    tsu_wear = root.find('.//SSDDevice.TSU_WearAware')
    
    if tsu_flin is not None:
        results['scheduler'] = 'FLIN'
    elif tsu_wear is not None:
        results['scheduler'] = 'WEAR_AWARE'
        results['wear_bias'] = float(tsu_wear.findtext('Wear_Bias', '0'))
        results['erase_count'] = int(tsu_wear.findtext('Total_Erase_Count', '0'))
    else:
        results['scheduler'] = 'Unknown'
    
    # Flash chip utilization
    chips = root.findall('.//SSDDevice.FlashChips')
    if chips:
        exec_times = []
        for chip in chips:
            exec_times.append(float(chip.get('Fraction_of_Time_in_Execution', '0')))
        results['chip_utilizations'] = exec_times
        results['avg_chip_utilization'] = np.mean(exec_times)
        results['chip_utilization_cv'] = np.std(exec_times) / np.mean(exec_times) if np.mean(exec_times) > 0 else 0
    
    return results

def calculate_fairness_metrics(results):
    """Calculate fairness metrics similar to original simulator."""
    flows = results['flows']
    if len(flows) < 2:
        return {'slowdown_ratio': 1.0, 'response_time_cv': 0.0, 'throughput_fairness': 1.0}
    
    response_times = [f['avg_response_time'] for f in flows]
    throughputs = [f['iops'] for f in flows]
    
    # Slowdown fairness (min/max ratio) - higher is fairer
    slowdown_ratio = min(response_times) / max(response_times) if max(response_times) > 0 else 1.0
    
    # Response time CV - lower is more fair
    rt_cv = np.std(response_times) / np.mean(response_times) if np.mean(response_times) > 0 else 0.0
    
    # Throughput fairness (Jain's index)
    if sum(throughputs) > 0:
        jain = (sum(throughputs) ** 2) / (len(throughputs) * sum(t**2 for t in throughputs))
    else:
        jain = 1.0
    
    return {
        'slowdown_ratio': slowdown_ratio,
        'response_time_cv': rt_cv,
        'throughput_fairness': jain
    }

def create_comparison_chart(flin, wear, output_file='flin_vs_wear_multiflow.png'):
    """Create comparison chart similar to user's original style."""
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('FLIN vs WEAR_AWARE: Multi-Flow Comparison\n(MQSim Synthetic Workload)', 
                 fontsize=14, fontweight='bold')
    
    flin_color = '#E74C3C'  # Red
    wear_color = '#27AE60'  # Green
    
    # Calculate fairness metrics
    flin_fair = calculate_fairness_metrics(flin)
    wear_fair = calculate_fairness_metrics(wear)
    
    labels = ['Multi-Flow\n(2x HIGH Priority)']
    x = np.arange(len(labels))
    width = 0.35
    
    # Chart 1: Slowdown Fairness (min/max)
    ax1 = axes[0, 0]
    flin_slowdown = [flin_fair['slowdown_ratio']]
    wear_slowdown = [wear_fair['slowdown_ratio']]
    
    bars1 = ax1.bar(x - width/2, flin_slowdown, width, label='FLIN', color=flin_color)
    bars2 = ax1.bar(x + width/2, wear_slowdown, width, label='WEAR_AWARE', color=wear_color)
    
    ax1.set_ylabel('Slowdown Fairness (min/max)')
    ax1.set_title('Slowdown Fairness\n↑ Higher = Fairer')
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.set_ylim(0, 1.1)
    ax1.legend()
    
    for bar, val in zip(bars1, flin_slowdown):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=10, fontweight='bold')
    for bar, val in zip(bars2, wear_slowdown):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    # Chart 2: Response Time per Flow
    ax2 = axes[0, 1]
    flin_rt = [f['avg_response_time'] for f in flin['flows']]
    wear_rt = [f['avg_response_time'] for f in wear['flows']]
    
    x2 = np.arange(len(flin_rt))
    flow_labels = [f"Flow {i}" for i in range(len(flin_rt))]
    
    bars1 = ax2.bar(x2 - width/2, flin_rt, width, label='FLIN', color=flin_color)
    bars2 = ax2.bar(x2 + width/2, wear_rt, width, label='WEAR_AWARE', color=wear_color)
    
    ax2.set_ylabel('Response Time (μs)')
    ax2.set_title('Per-Flow Response Time\n↓ Lower = Better')
    ax2.set_xticks(x2)
    ax2.set_xticklabels(flow_labels)
    ax2.legend()
    
    for bar in bars1:
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{int(bar.get_height())}', 
                ha='center', va='bottom', fontsize=9)
    for bar in bars2:
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{int(bar.get_height())}', 
                ha='center', va='bottom', fontsize=9)
    
    # Chart 3: Response Time CV (variance coefficient)
    ax3 = axes[1, 0]
    flin_cv = [flin_fair['response_time_cv']]
    wear_cv = [wear_fair['response_time_cv']]
    
    bars1 = ax3.bar(x - width/2, flin_cv, width, label='FLIN', color=flin_color)
    bars2 = ax3.bar(x + width/2, wear_cv, width, label='WEAR_AWARE', color=wear_color)
    
    ax3.set_ylabel('Coefficient of Variation')
    ax3.set_title('Response Time Variation\n↓ Lower = More Balanced')
    ax3.set_xticks(x)
    ax3.set_xticklabels(labels)
    ax3.legend()
    
    for bar, val in zip(bars1, flin_cv):
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.001, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=10, fontweight='bold')
    for bar, val in zip(bars2, wear_cv):
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.001, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    # Chart 4: Jain's Fairness Index
    ax4 = axes[1, 1]
    flin_jain = [flin_fair['throughput_fairness']]
    wear_jain = [wear_fair['throughput_fairness']]
    
    bars1 = ax4.bar(x - width/2, flin_jain, width, label='FLIN', color=flin_color)
    bars2 = ax4.bar(x + width/2, wear_jain, width, label='WEAR_AWARE', color=wear_color)
    
    ax4.set_ylabel("Jain's Fairness Index")
    ax4.set_title("Throughput Fairness (Jain's Index)\n↑ Higher = Fairer (max=1)")
    ax4.set_xticks(x)
    ax4.set_xticklabels(labels)
    ax4.set_ylim(0, 1.1)
    ax4.legend()
    
    for bar, val in zip(bars1, flin_jain):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=10, fontweight='bold')
    for bar, val in zip(bars2, wear_jain):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.02, f'{val:.4f}', 
                ha='center', va='bottom', fontsize=10, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"Chart saved to {output_file}")
    
    # Print summary
    print("\n" + "="*70)
    print("FLIN vs WEAR_AWARE Multi-Flow Comparison Summary")
    print("="*70)
    
    print(f"\n{'Flow Statistics':-^70}")
    print(f"{'Metric':<35} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print("-"*70)
    
    for i in range(len(flin['flows'])):
        print(f"Flow {i} Response Time (μs)            {flin['flows'][i]['avg_response_time']:>15} {wear['flows'][i]['avg_response_time']:>15}")
        print(f"Flow {i} IOPS                          {flin['flows'][i]['iops']:>15.2f} {wear['flows'][i]['iops']:>15.2f}")
    
    print(f"\n{'Fairness Metrics':-^70}")
    print(f"{'Metric':<35} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print("-"*70)
    print(f"{'Slowdown Fairness (min/max)':<35} {flin_fair['slowdown_ratio']:>15.4f} {wear_fair['slowdown_ratio']:>15.4f}")
    print(f"{'Response Time CV':<35} {flin_fair['response_time_cv']:>15.4f} {wear_fair['response_time_cv']:>15.4f}")
    print(f"{'Throughput Fairness (Jain)':<35} {flin_fair['throughput_fairness']:>15.4f} {wear_fair['throughput_fairness']:>15.4f}")
    
    print(f"\n{'System Statistics':-^70}")
    print(f"{'Metric':<35} {'FLIN':>15} {'WEAR_AWARE':>15}")
    print("-"*70)
    print(f"{'Flash Read Commands':<35} {flin['read_cmds']:>15,} {wear['read_cmds']:>15,}")
    print(f"{'Flash Write Commands':<35} {flin['write_cmds']:>15,} {wear['write_cmds']:>15,}")
    print(f"{'Chip Utilization CV':<35} {flin.get('chip_utilization_cv', 0):>15.4f} {wear.get('chip_utilization_cv', 0):>15.4f}")
    print("="*70)

if __name__ == "__main__":
    print("Loading FLIN multi-flow results...")
    flin = parse_multiflow_result('flin_multiflow_result.xml')
    print(f"  Scheduler: {flin.get('scheduler', 'Unknown')}, Flows: {len(flin['flows'])}")
    
    print("Loading WEAR_AWARE multi-flow results...")
    wear = parse_multiflow_result('wear_multiflow_result.xml')
    print(f"  Scheduler: {wear.get('scheduler', 'Unknown')}, Flows: {len(wear['flows'])}")
    
    print("\nGenerating comparison chart...")
    create_comparison_chart(flin, wear)


