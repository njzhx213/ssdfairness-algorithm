#!/usr/bin/env python3
"""
Generate comparison charts for FLIN vs WEAR_AWARE schedulers.
"""

import xml.etree.ElementTree as ET
import matplotlib.pyplot as plt
import numpy as np

def parse_result_file(filepath):
    """Parse MQSim result XML file."""
    tree = ET.parse(filepath)
    root = tree.getroot()
    
    results = {}
    
    # Host IO Flow stats
    io_flow = root.find('.//Host.IO_Flow')
    if io_flow is not None:
        results['request_count'] = int(io_flow.findtext('Request_Count', '0'))
        results['read_count'] = int(io_flow.findtext('Read_Request_Count', '0'))
        results['write_count'] = int(io_flow.findtext('Write_Request_Count', '0'))
        results['iops'] = float(io_flow.findtext('IOPS', '0'))
        results['bandwidth'] = float(io_flow.findtext('Bandwidth', '0'))
        results['avg_response_time'] = int(io_flow.findtext('Device_Response_Time', '0'))
        results['min_response_time'] = int(io_flow.findtext('Min_Device_Response_Time', '0'))
        results['max_response_time'] = int(io_flow.findtext('Max_Device_Response_Time', '0'))
    
    # IO Stream stats
    io_stream = root.find('.//SSDDevice.IO_Stream')
    if io_stream is not None:
        results['read_turnaround'] = int(io_stream.findtext('Average_Read_Transaction_Turnaround_Time', '0'))
        results['read_waiting'] = int(io_stream.findtext('Average_Read_Transaction_Waiting_Time', '0'))
        results['write_turnaround'] = int(io_stream.findtext('Average_Write_Transaction_Turnaround_Time', '0'))
        results['write_waiting'] = int(io_stream.findtext('Average_Write_Transaction_Waiting_Time', '0'))
    
    # FTL stats
    ftl = root.find('.//SSDDevice.FTL')
    if ftl is not None:
        results['read_cmds'] = int(ftl.get('Issued_Flash_Read_CMD', '0'))
        results['write_cmds'] = int(ftl.get('Issued_Flash_Program_CMD', '0'))
        results['gc_executions'] = int(ftl.get('Total_GC_Executions', '0'))
        results['cmt_hits'] = int(ftl.get('CMT_Hits', '0'))
    
    # TSU stats (check for both FLIN and WearAware)
    tsu_flin = root.find('.//SSDDevice.TSU_FLIN')
    tsu_wear = root.find('.//SSDDevice.TSU_WearAware')
    
    if tsu_flin is not None:
        results['scheduler'] = 'FLIN'
    elif tsu_wear is not None:
        results['scheduler'] = 'WEAR_AWARE'
        results['wear_bias'] = float(tsu_wear.findtext('Wear_Bias', '0'))
        results['erase_count'] = int(tsu_wear.findtext('Total_Erase_Count', '0'))
    
    # Flash chip utilization
    chips = root.findall('.//SSDDevice.FlashChips')
    if chips:
        exec_times = []
        idle_times = []
        for chip in chips:
            exec_times.append(float(chip.get('Fraction_of_Time_in_Execution', '0')))
            idle_times.append(float(chip.get('Fraction_of_Time_Idle', '0')))
        results['avg_chip_utilization'] = np.mean(exec_times)
        results['chip_utilization_std'] = np.std(exec_times)
    
    return results

def create_comparison_chart(flin_results, wear_results, output_file='flin_vs_wear_comparison.png'):
    """Create comparison chart."""
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('FLIN vs WEAR_AWARE: MQSim Storage Trace Comparison', fontsize=14, fontweight='bold')
    
    # Colors
    flin_color = '#E74C3C'  # Red
    wear_color = '#27AE60'  # Green
    
    labels = ['Storage Trace\n(Region 1)']
    x = np.arange(len(labels))
    width = 0.35
    
    # Chart 1: Response Time
    ax1 = axes[0, 0]
    flin_rt = [flin_results['avg_response_time']]
    wear_rt = [wear_results['avg_response_time']]
    
    bars1 = ax1.bar(x - width/2, flin_rt, width, label='FLIN', color=flin_color)
    bars2 = ax1.bar(x + width/2, wear_rt, width, label='WEAR_AWARE', color=wear_color)
    
    ax1.set_ylabel('Response Time (μs)')
    ax1.set_title('Average Device Response Time\n↓ Lower = Better')
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels)
    ax1.legend()
    
    for bar, val in zip(bars1, flin_rt):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{val}', ha='center', va='bottom')
    for bar, val in zip(bars2, wear_rt):
        ax1.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{val}', ha='center', va='bottom')
    
    # Chart 2: Read/Write Waiting Time
    ax2 = axes[0, 1]
    flin_read_wait = [flin_results['read_waiting']]
    wear_read_wait = [wear_results['read_waiting']]
    flin_write_wait = [flin_results['write_waiting']]
    wear_write_wait = [wear_results['write_waiting']]
    
    x2 = np.arange(2)
    bars1 = ax2.bar(x2 - width/2, [flin_results['read_waiting'], flin_results['write_waiting']], 
                    width, label='FLIN', color=flin_color)
    bars2 = ax2.bar(x2 + width/2, [wear_results['read_waiting'], wear_results['write_waiting']], 
                    width, label='WEAR_AWARE', color=wear_color)
    
    ax2.set_ylabel('Waiting Time (ns)')
    ax2.set_title('Transaction Waiting Time\n↓ Lower = Better')
    ax2.set_xticks(x2)
    ax2.set_xticklabels(['Read', 'Write'])
    ax2.legend()
    
    for bar in bars1:
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{int(bar.get_height())}', 
                ha='center', va='bottom', fontsize=9)
    for bar in bars2:
        ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{int(bar.get_height())}', 
                ha='center', va='bottom', fontsize=9)
    
    # Chart 3: Flash Commands Issued
    ax3 = axes[1, 0]
    flin_cmds = [flin_results['read_cmds'] / 1e6, flin_results['write_cmds'] / 1e6]
    wear_cmds = [wear_results['read_cmds'] / 1e6, wear_results['write_cmds'] / 1e6]
    
    x3 = np.arange(2)
    bars1 = ax3.bar(x3 - width/2, flin_cmds, width, label='FLIN', color=flin_color)
    bars2 = ax3.bar(x3 + width/2, wear_cmds, width, label='WEAR_AWARE', color=wear_color)
    
    ax3.set_ylabel('Commands (Millions)')
    ax3.set_title('Flash Commands Issued\n↓ Lower = Less Wear')
    ax3.set_xticks(x3)
    ax3.set_xticklabels(['Read', 'Write/Program'])
    ax3.legend()
    
    for bar in bars1:
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{bar.get_height():.2f}M', 
                ha='center', va='bottom', fontsize=9)
    for bar in bars2:
        ax3.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f'{bar.get_height():.2f}M', 
                ha='center', va='bottom', fontsize=9)
    
    # Chart 4: Chip Utilization Balance
    ax4 = axes[1, 1]
    flin_util = [flin_results['avg_chip_utilization'] * 100]
    wear_util = [wear_results['avg_chip_utilization'] * 100]
    flin_std = [flin_results['chip_utilization_std'] * 100]
    wear_std = [wear_results['chip_utilization_std'] * 100]
    
    bars1 = ax4.bar(x - width/2, flin_util, width, label='FLIN', color=flin_color, yerr=flin_std, capsize=5)
    bars2 = ax4.bar(x + width/2, wear_util, width, label='WEAR_AWARE', color=wear_color, yerr=wear_std, capsize=5)
    
    ax4.set_ylabel('Chip Utilization (%)')
    ax4.set_title('Flash Chip Utilization\n(Error bars = Balance)')
    ax4.set_xticks(x)
    ax4.set_xticklabels(labels)
    ax4.legend()
    
    for bar, val in zip(bars1, flin_util):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1, f'{val:.3f}%', 
                ha='center', va='bottom', fontsize=9)
    for bar, val in zip(bars2, wear_util):
        ax4.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.1, f'{val:.3f}%', 
                ha='center', va='bottom', fontsize=9)
    
    plt.tight_layout()
    plt.savefig(output_file, dpi=150, bbox_inches='tight')
    print(f"Chart saved to {output_file}")
    
    # Print summary
    print("\n" + "="*60)
    print("FLIN vs WEAR_AWARE Comparison Summary")
    print("="*60)
    print(f"{'Metric':<30} {'FLIN':>12} {'WEAR_AWARE':>12}")
    print("-"*60)
    print(f"{'Avg Response Time (μs)':<30} {flin_results['avg_response_time']:>12} {wear_results['avg_response_time']:>12}")
    print(f"{'Read Waiting Time (ns)':<30} {flin_results['read_waiting']:>12} {wear_results['read_waiting']:>12}")
    print(f"{'Write Waiting Time (ns)':<30} {flin_results['write_waiting']:>12} {wear_results['write_waiting']:>12}")
    print(f"{'Read Commands (M)':<30} {flin_results['read_cmds']/1e6:>12.2f} {wear_results['read_cmds']/1e6:>12.2f}")
    print(f"{'Write Commands (M)':<30} {flin_results['write_cmds']/1e6:>12.2f} {wear_results['write_cmds']/1e6:>12.2f}")
    print(f"{'Chip Utilization (%)':<30} {flin_results['avg_chip_utilization']*100:>12.4f} {wear_results['avg_chip_utilization']*100:>12.4f}")
    print("="*60)

if __name__ == "__main__":
    print("Loading FLIN results...")
    flin = parse_result_file('flin_storage_result.xml')
    print(f"  Scheduler: {flin.get('scheduler', 'Unknown')}")
    
    print("Loading WEAR_AWARE results...")
    wear = parse_result_file('wear_storage_result.xml')
    print(f"  Scheduler: {wear.get('scheduler', 'Unknown')}")
    
    print("\nGenerating comparison chart...")
    create_comparison_chart(flin, wear)


