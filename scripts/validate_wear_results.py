#!/usr/bin/env python3
"""
验证真实 traces 损耗均衡测试结果的合理性
"""

import csv
from pathlib import Path
import math

PROJECT_ROOT = Path(__file__).parent.parent

def analyze_trace(trace_path):
    """分析 trace 文件特征"""
    stats = {
        'total': 0,
        'reads': 0,
        'writes': 0,
        'total_bytes': 0,
        'write_bytes': 0,
        'users': set(),
        'min_size': float('inf'),
        'max_size': 0,
    }
    
    with open(trace_path, 'r') as f:
        reader = csv.DictReader(f)
        for row in reader:
            stats['total'] += 1
            size = int(row['size'])
            stats['total_bytes'] += size
            stats['users'].add(row['user_id'])
            stats['min_size'] = min(stats['min_size'], size)
            stats['max_size'] = max(stats['max_size'], size)
            
            if row['type'] == 'READ':
                stats['reads'] += 1
            else:
                stats['writes'] += 1
                stats['write_bytes'] += size
    
    stats['users'] = len(stats['users'])
    return stats


def parse_wear_csv(wear_path):
    """解析损耗统计 CSV"""
    metrics = {}
    with open(wear_path, 'r') as f:
        reader = csv.reader(f)
        for row in reader:
            if len(row) >= 2 and row[0] != 'metric':
                try:
                    metrics[row[0]] = float(row[1])
                except ValueError:
                    metrics[row[0]] = row[1]
    return metrics


def validate_metrics(trace_name, trace_stats, wear_metrics):
    """验证指标合理性"""
    print(f"\n{'='*70}")
    print(f"  {trace_name} 验证报告")
    print(f"{'='*70}")
    
    # Trace 特征
    print(f"\n【Trace 特征】")
    print(f"  总请求: {trace_stats['total']:,}")
    print(f"  读: {trace_stats['reads']:,} ({trace_stats['reads']/trace_stats['total']*100:.1f}%)")
    print(f"  写: {trace_stats['writes']:,} ({trace_stats['writes']/trace_stats['total']*100:.1f}%)")
    print(f"  用户数: {trace_stats['users']}")
    print(f"  总 I/O: {trace_stats['total_bytes']/1024/1024:.1f} MB")
    print(f"  写 I/O: {trace_stats['write_bytes']/1024/1024:.1f} MB")
    print(f"  请求大小: {trace_stats['min_size']/1024:.1f} KB - {trace_stats['max_size']/1024/1024:.1f} MB")
    
    # 损耗指标
    print(f"\n【损耗均衡指标】")
    total_erases = int(wear_metrics.get('total_erases', 0))
    min_erase = int(wear_metrics.get('min_erase_count', 0))
    max_erase = int(wear_metrics.get('max_erase_count', 0))
    avg_erase = wear_metrics.get('avg_erase_count', 0)
    stddev = wear_metrics.get('erase_stddev', 0)
    cv = wear_metrics.get('wear_cv', 0)
    lifetime = wear_metrics.get('estimated_lifetime_s', -1)
    num_blocks = int(wear_metrics.get('num_blocks', 1024))
    
    print(f"  总擦除次数: {total_erases:,}")
    print(f"  擦除范围: {min_erase} - {max_erase}")
    print(f"  平均擦除: {avg_erase:.2f}")
    print(f"  标准差: {stddev:.2f}")
    print(f"  变异系数 (CV): {cv:.4f}")
    print(f"  预估寿命: {lifetime:.2f} 时间单位")
    
    # 验证逻辑
    print(f"\n【合理性验证】")
    issues = []
    
    # 1. 擦除次数应该与写入量成比例
    # 每块 = 256 页 * 4KB = 1MB
    block_size = 256 * 4096  # 1MB
    expected_erases = trace_stats['write_bytes'] / block_size
    ratio = total_erases / expected_erases if expected_erases > 0 else 0
    
    print(f"  1. 擦除次数检验:")
    print(f"     写入数据: {trace_stats['write_bytes']/1024/1024:.1f} MB")
    print(f"     理论最小擦除: {expected_erases:.0f} (假设完美分布)")
    print(f"     实际擦除: {total_erases}")
    print(f"     比例: {ratio:.2f}x")
    
    if ratio < 0.5:
        issues.append(f"擦除次数过低 (比例={ratio:.2f})")
    elif ratio > 10:
        issues.append(f"擦除次数过高 (比例={ratio:.2f})，可能存在热点")
    else:
        print(f"     ✅ 合理 (擦除次数在预期范围内)")
    
    # 2. CV 评估
    print(f"\n  2. 损耗均衡评估 (CV={cv:.4f}):")
    if cv == 0:
        print(f"     ✅ 完美均衡 (无擦除或完全均匀)")
    elif cv < 0.2:
        print(f"     ✅ 优秀均衡 (CV < 0.2)")
    elif cv < 0.5:
        print(f"     ⚠️  良好均衡 (0.2 ≤ CV < 0.5)")
    elif cv < 1.0:
        print(f"     ⚠️  中等均衡 (0.5 ≤ CV < 1.0)")
    else:
        print(f"     ❌ 较差均衡 (CV ≥ 1.0)，存在热点块")
        issues.append(f"CV 过高 ({cv:.2f})，损耗不均")
    
    # 3. 擦除范围检验
    print(f"\n  3. 擦除范围检验:")
    erase_range = max_erase - min_erase
    range_ratio = erase_range / avg_erase if avg_erase > 0 else 0
    print(f"     范围: {erase_range} (max-min)")
    print(f"     范围/平均: {range_ratio:.2f}")
    
    if max_erase == 0:
        print(f"     ✅ 无擦除 (写入量不足以触发擦除)")
    elif range_ratio < 1:
        print(f"     ✅ 擦除分布紧凑")
    elif range_ratio < 5:
        print(f"     ⚠️  擦除分布适中")
    else:
        print(f"     ❌ 擦除分布过宽，存在热点")
        issues.append(f"擦除范围过大 ({erase_range})")
    
    # 4. 寿命预测验证
    print(f"\n  4. 寿命预测验证:")
    max_pe = 3000  # 默认 TLC 最大 P/E 周期
    remaining_cycles = max_pe - max_erase
    print(f"     最大 P/E 周期: {max_pe}")
    print(f"     剩余周期: {remaining_cycles}")
    print(f"     预估寿命: {lifetime:.2f} 时间单位")
    
    if lifetime > 0:
        print(f"     ✅ 寿命预测正常")
    elif total_erases == 0:
        print(f"     ⚠️  无法预测 (无擦除)")
    else:
        issues.append("寿命预测异常")
    
    # 总结
    print(f"\n【总结】")
    if not issues:
        print(f"  ✅ 所有指标验证通过！")
    else:
        print(f"  ⚠️  发现 {len(issues)} 个问题:")
        for issue in issues:
            print(f"     - {issue}")
    
    return len(issues) == 0


def main():
    print("=" * 70)
    print("       真实 Traces 损耗均衡结果验证")
    print("=" * 70)
    
    traces = [
        ("SSDTRACE-00", "traces/converted/ssdtrace_50k.csv", "results/validation/ssdtrace_wear_wear.csv"),
        ("Baleen Region1", "traces/converted/baleen_region1_50k.csv", "results/validation/baleen_region1_wear_wear.csv"),
        ("Baleen Region4", "traces/converted/baleen_region4_50k.csv", "results/validation/baleen_region4_wear_wear.csv"),
    ]
    
    all_passed = True
    
    for name, trace_path, wear_path in traces:
        trace_file = PROJECT_ROOT / trace_path
        wear_file = PROJECT_ROOT / wear_path
        
        if not trace_file.exists():
            print(f"\n⚠️  跳过 {name}: trace 文件不存在")
            continue
        if not wear_file.exists():
            print(f"\n⚠️  跳过 {name}: 损耗结果文件不存在")
            continue
        
        trace_stats = analyze_trace(trace_file)
        wear_metrics = parse_wear_csv(wear_file)
        
        passed = validate_metrics(name, trace_stats, wear_metrics)
        if not passed:
            all_passed = False
    
    print("\n" + "=" * 70)
    if all_passed:
        print("  ✅ 所有 traces 验证通过!")
    else:
        print("  ⚠️  部分 traces 存在问题，请检查上述详情")
    print("=" * 70)


if __name__ == "__main__":
    main()







