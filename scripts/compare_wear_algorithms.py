#!/usr/bin/env python3
"""
对比损耗均衡算法前后的效果
比较: RR (无损耗均衡) vs WEAR (有损耗均衡)
"""

import subprocess
import csv
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
EXE = PROJECT_ROOT / "build" / "Release" / "ssd-fairness.exe"
RESULTS_DIR = PROJECT_ROOT / "results" / "comparison"

def run_test(trace_path, scheduler, output_name, wear_blocks=1024):
    """运行单个测试"""
    results_path = RESULTS_DIR / f"{output_name}.csv"
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        str(EXE),
        "--trace", str(trace_path),
        "--scheduler", scheduler,
        "--results", str(results_path),
    ]
    
    if scheduler == "wear":
        cmd.extend([
            "--wear-blocks", str(wear_blocks),
            "--wear-pe-cycles", "3000",
            "--wear-hot-threshold", "10",
            "--wear-bias", "0.5",
        ])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout


def parse_output(output):
    """解析输出中的关键指标"""
    metrics = {}
    lines = output.split('\n')
    
    for line in lines:
        if "Fairness Index (combined)" in line:
            metrics['fairness'] = float(line.split(':')[1].strip())
        elif "Fairness Index (throughput)" in line:
            metrics['throughput_fairness'] = float(line.split(':')[1].strip())
        elif "Fairness Index (latency)" in line:
            metrics['latency_fairness'] = float(line.split(':')[1].strip())
        elif "Total erases:" in line:
            metrics['total_erases'] = int(line.split(':')[1].strip())
        elif "Min erase count:" in line:
            metrics['min_erase'] = int(line.split(':')[1].strip())
        elif "Max erase count:" in line:
            metrics['max_erase'] = int(line.split(':')[1].strip())
        elif "Avg erase count:" in line:
            metrics['avg_erase'] = float(line.split(':')[1].strip())
        elif "Erase stddev:" in line:
            metrics['stddev'] = float(line.split(':')[1].strip())
        elif "Wear CV:" in line:
            metrics['cv'] = float(line.split(':')[1].strip())
        elif "Est. remaining lifetime:" in line:
            val = line.split(':')[1].strip().split()[0]
            metrics['lifetime'] = float(val)
        elif "Throughput (MB/s):" in line:
            metrics['throughput_mbps'] = float(line.split(':')[1].strip())
        elif "Average latency (s):" in line:
            metrics['avg_latency'] = float(line.split(':')[1].strip())
        elif "Completed requests:" in line:
            parts = line.split()
            metrics['completed'] = int(parts[2])
            metrics['sim_time'] = float(parts[4].rstrip('s'))
    
    return metrics


def print_comparison(trace_name, rr_metrics, wear_metrics):
    """打印对比结果"""
    print(f"\n{'='*80}")
    print(f"  {trace_name} - 算法对比")
    print(f"{'='*80}")
    
    # 表头
    print(f"\n{'指标':<25} {'RR (无损耗均衡)':<20} {'WEAR (有损耗均衡)':<20} {'改进':<15}")
    print("-" * 80)
    
    # 损耗分布指标
    print(f"\n【损耗分布指标】")
    
    if 'total_erases' in wear_metrics:
        rr_erases = rr_metrics.get('total_erases', 'N/A')
        wear_erases = wear_metrics.get('total_erases', 'N/A')
        print(f"{'总擦除次数':<25} {'N/A':<20} {wear_erases:<20} {'-':<15}")
        
        rr_max = rr_metrics.get('max_erase', 'N/A')
        wear_max = wear_metrics.get('max_erase', 'N/A')
        rr_min = rr_metrics.get('min_erase', 'N/A')
        wear_min = wear_metrics.get('min_erase', 'N/A')
        print(f"{'擦除范围 (min-max)':<25} {'N/A':<20} {f'{wear_min}-{wear_max}':<20} {'-':<15}")
        
        rr_cv = rr_metrics.get('cv', 'N/A')
        wear_cv = wear_metrics.get('cv', 0)
        cv_status = "✅ 优秀" if wear_cv < 0.2 else ("⚠️ 良好" if wear_cv < 0.5 else "❌ 需改进")
        print(f"{'变异系数 (CV)':<25} {'N/A':<20} {wear_cv:<20.4f} {cv_status:<15}")
        
        wear_lifetime = wear_metrics.get('lifetime', -1)
        print(f"{'预估寿命':<25} {'N/A':<20} {wear_lifetime:<20.2f} {'-':<15}")
    
    # 性能指标
    print(f"\n【性能指标】")
    
    rr_tp = rr_metrics.get('throughput_mbps', 0)
    wear_tp = wear_metrics.get('throughput_mbps', 0)
    tp_diff = ((wear_tp - rr_tp) / rr_tp * 100) if rr_tp > 0 else 0
    tp_status = f"{tp_diff:+.1f}%" if abs(tp_diff) > 0.1 else "持平"
    print(f"{'吞吐量 (MB/s)':<25} {rr_tp:<20.2f} {wear_tp:<20.2f} {tp_status:<15}")
    
    rr_lat = rr_metrics.get('avg_latency', 0) * 1000  # 转换为 ms
    wear_lat = wear_metrics.get('avg_latency', 0) * 1000
    lat_diff = ((wear_lat - rr_lat) / rr_lat * 100) if rr_lat > 0 else 0
    lat_status = f"{lat_diff:+.1f}%" if abs(lat_diff) > 0.1 else "持平"
    print(f"{'平均延迟 (ms)':<25} {rr_lat:<20.4f} {wear_lat:<20.4f} {lat_status:<15}")
    
    # 公平性指标
    print(f"\n【公平性指标】")
    
    rr_fair = rr_metrics.get('fairness', 0)
    wear_fair = wear_metrics.get('fairness', 0)
    fair_diff = ((wear_fair - rr_fair) / rr_fair * 100) if rr_fair > 0 else 0
    fair_status = f"{fair_diff:+.1f}%" if abs(fair_diff) > 0.1 else "持平"
    print(f"{'综合公平性':<25} {rr_fair:<20.4f} {wear_fair:<20.4f} {fair_status:<15}")
    
    rr_tp_fair = rr_metrics.get('throughput_fairness', 0)
    wear_tp_fair = wear_metrics.get('throughput_fairness', 0)
    print(f"{'吞吐量公平性':<25} {rr_tp_fair:<20.4f} {wear_tp_fair:<20.4f}")
    
    rr_lat_fair = rr_metrics.get('latency_fairness', 0)
    wear_lat_fair = wear_metrics.get('latency_fairness', 0)
    print(f"{'延迟公平性':<25} {rr_lat_fair:<20.4f} {wear_lat_fair:<20.4f}")


def main():
    print("=" * 80)
    print("        损耗均衡算法对比测试")
    print("        RR (无损耗均衡) vs WEAR (有损耗均衡)")
    print("=" * 80)
    
    # 测试用例
    test_cases = [
        ("热数据场景", PROJECT_ROOT / "test_data" / "traces" / "wear_hot_data.csv", 256),
        ("冷数据场景", PROJECT_ROOT / "test_data" / "traces" / "wear_cold_data.csv", 256),
        ("混合场景", PROJECT_ROOT / "test_data" / "traces" / "wear_mixed.csv", 256),
        ("倾斜场景", PROJECT_ROOT / "test_data" / "traces" / "wear_skewed.csv", 256),
        ("真实 SSDTRACE", PROJECT_ROOT / "traces" / "converted" / "ssdtrace_50k.csv", 1024),
        ("真实 Baleen", PROJECT_ROOT / "traces" / "converted" / "baleen_region1_50k.csv", 1024),
    ]
    
    all_results = []
    
    for name, trace_path, blocks in test_cases:
        if not trace_path.exists():
            print(f"\n⚠️  跳过 {name}: 文件不存在")
            continue
        
        print(f"\n测试中: {name}...")
        
        # 运行 RR
        rr_output = run_test(trace_path, "rr", f"{trace_path.stem}_rr", blocks)
        rr_metrics = parse_output(rr_output)
        
        # 运行 WEAR
        wear_output = run_test(trace_path, "wear", f"{trace_path.stem}_wear", blocks)
        wear_metrics = parse_output(wear_output)
        
        # 打印对比
        print_comparison(name, rr_metrics, wear_metrics)
        
        all_results.append({
            'trace': name,
            'rr': rr_metrics,
            'wear': wear_metrics,
        })
    
    # 汇总表格
    print("\n" + "=" * 80)
    print("                          汇总对比表")
    print("=" * 80)
    
    print(f"\n{'场景':<15} {'CV':<10} {'擦除范围':<15} {'寿命':<12} {'公平性':<10} {'吞吐量':<12}")
    print("-" * 80)
    
    for r in all_results:
        wear = r['wear']
        cv = wear.get('cv', 'N/A')
        cv_str = f"{cv:.4f}" if isinstance(cv, float) else cv
        
        min_e = wear.get('min_erase', 'N/A')
        max_e = wear.get('max_erase', 'N/A')
        range_str = f"{min_e}-{max_e}" if min_e != 'N/A' else 'N/A'
        
        lifetime = wear.get('lifetime', -1)
        lifetime_str = f"{lifetime:.1f}" if lifetime > 0 else "N/A"
        
        fairness = wear.get('fairness', 0)
        throughput = wear.get('throughput_mbps', 0)
        
        print(f"{r['trace']:<15} {cv_str:<10} {range_str:<15} {lifetime_str:<12} {fairness:<10.4f} {throughput:<12.2f}")
    
    print("\n" + "=" * 80)
    print("测试完成！")
    print("=" * 80)


if __name__ == "__main__":
    main()







