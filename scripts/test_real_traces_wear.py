#!/usr/bin/env python3
"""
测试真实世界 traces 的损耗均衡指标
支持: ssdtrace (blktrace 格式) 和 Baleen/storage 格式

生成指标:
- 损耗分布统计 (min/max/avg/stddev/CV)
- 寿命预测
- 公平性指标
"""

import os
import sys
import subprocess
import csv
import gzip
from pathlib import Path
from collections import defaultdict
import time

# 项目根目录
PROJECT_ROOT = Path(__file__).parent.parent
TRACES_DIR = PROJECT_ROOT / "traces"
RESULTS_DIR = PROJECT_ROOT / "results" / "real_traces"
BUILD_DIR = PROJECT_ROOT / "build"

# Baleen 操作类型映射
OP_MAP = {
    1: "READ",   # GET_TEMP
    2: "READ",   # GET_PERM
    3: "WRITE",  # PUT_TEMP
    4: "WRITE",  # PUT_PERM
    5: "READ",   # GET_NOT_INIT
    6: "WRITE",  # PUT_NOT_INIT
}


def convert_ssdtrace(input_path: Path, output_path: Path, max_events: int = 50000):
    """转换 blktrace 格式到 CSV"""
    print(f"\n{'='*60}")
    print(f"转换 SSDTRACE: {input_path.name}")
    print(f"{'='*60}")
    
    # Open input file
    if str(input_path).endswith('.gz'):
        infile = gzip.open(str(input_path), 'rt', encoding='utf-8', errors='ignore')
    else:
        infile = open(str(input_path), 'r', encoding='utf-8', errors='ignore')
    
    process_to_uid = {}
    next_uid = 0
    events = []
    stats = {'read': 0, 'write': 0, 'total_bytes': 0}
    
    try:
        for line in infile:
            parts = line.strip().split()
            if len(parts) < 10:
                continue
            
            try:
                timestamp = float(parts[3])
                pid = parts[4]
                action = parts[5]
                rwbs = parts[6]
                
                # Only process Q (queue) events
                if action != 'Q':
                    continue
                
                if parts[8] != '+':
                    continue
                
                lba = int(parts[7])
                sectors = int(parts[9])
                size_bytes = sectors * 512
                
                # Process name
                process_name = pid
                if parts[-1].startswith('[') and parts[-1].endswith(']'):
                    process_name = parts[-1][1:-1]
                
                process_id = f"{process_name}_{pid}"
                
                if process_id not in process_to_uid:
                    process_to_uid[process_id] = next_uid
                    next_uid += 1
                uid = process_to_uid[process_id]
                
                op_type = 'WRITE' if 'W' in rwbs.upper() else 'READ'
                if op_type == 'READ':
                    stats['read'] += 1
                else:
                    stats['write'] += 1
                stats['total_bytes'] += size_bytes
                
                ts_us = int(timestamp * 1_000_000)
                byte_addr = lba * 512
                
                events.append({
                    'ts': ts_us,
                    'process': process_id,
                    'uid': uid,
                    'op': op_type,
                    'addr': byte_addr,
                    'size': size_bytes
                })
                
                if len(events) >= max_events:
                    break
                    
            except (ValueError, IndexError):
                continue
                
    finally:
        infile.close()
    
    # Normalize timestamps
    if events:
        min_ts = min(e['ts'] for e in events)
        for e in events:
            e['ts'] -= min_ts
    
    # Write output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        f.write("timestamp,process_id,user_id,type,address,size\n")
        for evt in sorted(events, key=lambda e: e['ts']):
            f.write(f"{evt['ts']},{evt['process']},{evt['uid']},{evt['op']},0x{evt['addr']:x},{evt['size']}\n")
    
    print(f"  转换完成: {len(events)} 事件")
    print(f"  读: {stats['read']}, 写: {stats['write']}")
    print(f"  用户数: {len(process_to_uid)}")
    print(f"  总 I/O: {stats['total_bytes'] / (1024*1024):.1f} MB")
    
    return len(events), stats, process_to_uid


def convert_baleen(input_path: Path, output_path: Path, max_events: int = 50000):
    """转换 Baleen 格式到 CSV"""
    print(f"\n{'='*60}")
    print(f"转换 BALEEN: {input_path.name}")
    print(f"{'='*60}")
    
    user_map = {}
    next_user_id = 0
    rows = []
    stats = {'read': 0, 'write': 0, 'total_bytes': 0}
    
    BLOCK_SIZE = 4 * 1024 * 1024  # 4MB blocks in Baleen
    
    with open(input_path, 'r') as f:
        for line in f:
            if not line.strip() or line.startswith('#'):
                continue
            
            parts = line.strip().split()
            if len(parts) < 7:
                continue
            
            try:
                block_id = int(parts[0])
                byte_offset = int(parts[1])
                io_size = int(parts[2])
                timestamp = float(parts[3])
                op_code = int(parts[4])
                user_namespace = int(parts[5])
                user_name = int(parts[6])
                
                user_key = f"{user_namespace}:{user_name}"
                if user_key not in user_map:
                    user_map[user_key] = next_user_id
                    next_user_id += 1
                user_id = user_map[user_key]
                
                address = block_id * BLOCK_SIZE + byte_offset
                op_type = OP_MAP.get(op_code, "READ")
                timestamp_us = int(timestamp * 1_000_000)
                
                if op_type == 'READ':
                    stats['read'] += 1
                else:
                    stats['write'] += 1
                stats['total_bytes'] += io_size
                
                rows.append({
                    'ts': timestamp_us,
                    'process': user_key,
                    'uid': user_id,
                    'op': op_type,
                    'addr': address,
                    'size': io_size
                })
                
                if len(rows) >= max_events:
                    break
                
            except (ValueError, IndexError):
                continue
    
    # Sort by timestamp
    rows.sort(key=lambda r: r['ts'])
    
    # Normalize timestamps
    if rows:
        min_ts = rows[0]['ts']
        for row in rows:
            row['ts'] -= min_ts
    
    # Write output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', encoding='utf-8', newline='') as f:
        f.write("timestamp,process_id,user_id,type,address,size\n")
        for row in rows:
            f.write(f"{row['ts']},{row['process']},{row['uid']},{row['op']},0x{row['addr']:x},{row['size']}\n")
    
    print(f"  转换完成: {len(rows)} 事件")
    print(f"  读: {stats['read']}, 写: {stats['write']}")
    print(f"  用户数: {len(user_map)}")
    print(f"  总 I/O: {stats['total_bytes'] / (1024*1024):.1f} MB")
    
    return len(rows), stats, user_map


def run_simulator(trace_path: Path, output_name: str, scheduler: str = "wear",
                  wear_blocks: int = 1024, wear_pe_cycles: int = 3000,
                  wear_hot_threshold: int = 10, wear_bias: float = 0.5):
    """运行模拟器并收集指标"""
    
    # 查找可执行文件
    exe_candidates = [
        BUILD_DIR / "Release" / "ssd-fairness.exe",
        BUILD_DIR / "Debug" / "ssd-fairness.exe",
        BUILD_DIR / "ssd-fairness.exe",
        PROJECT_ROOT / "build_win" / "Release" / "ssd-fairness.exe",
    ]
    
    exe_path = None
    for candidate in exe_candidates:
        if candidate.exists():
            exe_path = candidate
            break
    
    if not exe_path:
        print(f"错误: 找不到 ssd-fairness 可执行文件")
        print(f"请先编译项目: cd build && cmake --build . --config Release")
        return None
    
    results_path = RESULTS_DIR / f"{output_name}_{scheduler}.csv"
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    
    cmd = [
        str(exe_path),
        "--trace", str(trace_path),
        "--scheduler", scheduler,
        "--results", str(results_path),
    ]
    
    if scheduler == "wear":
        cmd.extend([
            "--wear-blocks", str(wear_blocks),
            "--wear-pe-cycles", str(wear_pe_cycles),
            "--wear-hot-threshold", str(wear_hot_threshold),
            "--wear-bias", str(wear_bias),
        ])
    
    print(f"\n运行: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        print(result.stdout)
        if result.stderr:
            print(f"STDERR: {result.stderr}")
        return results_path, result.stdout
    except subprocess.TimeoutExpired:
        print("超时!")
        return None
    except Exception as e:
        print(f"错误: {e}")
        return None


def parse_wear_output(output: str) -> dict:
    """解析模拟器输出中的损耗统计"""
    metrics = {}
    lines = output.split('\n')
    
    in_wear_section = False
    for line in lines:
        if "Wear Leveling Statistics" in line:
            in_wear_section = True
            continue
        if in_wear_section:
            if "===" in line:
                in_wear_section = False
                continue
            if ":" in line:
                key, val = line.split(":", 1)
                key = key.strip()
                val = val.strip().split()[0]  # Take first value
                try:
                    if '.' in val:
                        metrics[key] = float(val)
                    else:
                        metrics[key] = int(val)
                except ValueError:
                    metrics[key] = val
        
        # Also parse fairness indices
        if "Fairness Index" in line:
            parts = line.split(":")
            if len(parts) == 2:
                key = parts[0].strip()
                try:
                    metrics[key] = float(parts[1].strip())
                except ValueError:
                    pass
        
        if "Throughput" in line and "MB/s" in line:
            try:
                metrics["Throughput_MBps"] = float(line.split(":")[1].strip())
            except:
                pass
    
    return metrics


def main():
    print("=" * 70)
    print("          真实世界 Traces 损耗均衡测试")
    print("=" * 70)
    
    # 定义要测试的 traces
    traces_to_test = []
    
    # 1. SSDTRACE
    ssdtrace_input = TRACES_DIR / "ssdtrace-00" / "ssdtrace-00"
    ssdtrace_csv = TRACES_DIR / "converted" / "ssdtrace_50k.csv"
    if ssdtrace_input.exists():
        traces_to_test.append({
            'name': 'ssdtrace',
            'input': ssdtrace_input,
            'csv': ssdtrace_csv,
            'type': 'ssdtrace',
            'max_events': 50000,
        })
    
    # 2. Baleen Storage traces - 每个 Region 选一个
    baleen_regions = [
        ("Region1", TRACES_DIR / "storage" / "201910" / "Region1" / "full_0_0.1.trace"),
        ("Region4", TRACES_DIR / "storage" / "202110" / "Region4" / "full_0_0.1.trace"),
        ("Region5", TRACES_DIR / "storage" / "20230325" / "Region5" / "full_0_0.1.trace"),
    ]
    
    for region_name, trace_path in baleen_regions:
        if trace_path.exists():
            traces_to_test.append({
                'name': f'baleen_{region_name.lower()}',
                'input': trace_path,
                'csv': TRACES_DIR / "converted" / f"baleen_{region_name.lower()}_50k.csv",
                'type': 'baleen',
                'max_events': 50000,
            })
    
    if not traces_to_test:
        print("错误: 没有找到可测试的 traces!")
        print(f"  检查: {TRACES_DIR / 'ssdtrace-00'}")
        print(f"  检查: {TRACES_DIR / 'storage'}")
        return 1
    
    print(f"\n找到 {len(traces_to_test)} 个 traces 可测试:")
    for t in traces_to_test:
        print(f"  - {t['name']} ({t['type']})")
    
    # 转换 traces
    print("\n" + "=" * 70)
    print("           STEP 1: 转换 Traces")
    print("=" * 70)
    
    converted_traces = []
    for trace_info in traces_to_test:
        csv_path = trace_info['csv']
        
        # 检查是否已转换
        if csv_path.exists():
            print(f"\n[跳过] 已存在: {csv_path.name}")
            converted_traces.append(trace_info)
            continue
        
        try:
            if trace_info['type'] == 'ssdtrace':
                convert_ssdtrace(trace_info['input'], csv_path, trace_info['max_events'])
            else:
                convert_baleen(trace_info['input'], csv_path, trace_info['max_events'])
            converted_traces.append(trace_info)
        except Exception as e:
            print(f"转换失败: {trace_info['name']}: {e}")
    
    # 运行测试
    print("\n" + "=" * 70)
    print("           STEP 2: 运行损耗均衡测试")
    print("=" * 70)
    
    all_results = []
    schedulers = ['wear', 'rr', 'flin']
    
    for trace_info in converted_traces:
        for sched in schedulers:
            print(f"\n{'='*60}")
            print(f"测试: {trace_info['name']} + {sched}")
            print(f"{'='*60}")
            
            result = run_simulator(
                trace_info['csv'], 
                trace_info['name'],
                scheduler=sched
            )
            
            if result:
                results_path, output = result
                metrics = parse_wear_output(output)
                metrics['trace'] = trace_info['name']
                metrics['scheduler'] = sched
                all_results.append(metrics)
    
    # 生成报告
    print("\n" + "=" * 70)
    print("           STEP 3: 损耗均衡指标报告")
    print("=" * 70)
    
    # 打印表格
    print(f"\n{'Trace':<20} {'Scheduler':<8} {'Erases':<10} {'Max':<8} {'CV':<8} {'Lifetime':<10} {'Fairness':<10}")
    print("-" * 84)
    
    for r in all_results:
        print(f"{r.get('trace', 'N/A'):<20} "
              f"{r.get('scheduler', 'N/A'):<8} "
              f"{r.get('Total erases', 'N/A'):<10} "
              f"{r.get('Max erase count', 'N/A'):<8} "
              f"{r.get('Wear CV', 'N/A'):<8.2f} " if isinstance(r.get('Wear CV'), (int, float)) else f"{'N/A':<8} "
              f"{r.get('Est. remaining lifetime', 'N/A'):<10} "
              f"{r.get('Fairness Index (combined)', 'N/A'):<10.4f}" if isinstance(r.get('Fairness Index (combined)'), (int, float)) else f"{'N/A':<10}")
    
    # 保存汇总 CSV
    summary_path = RESULTS_DIR / "wear_test_summary.csv"
    with open(summary_path, 'w', newline='') as f:
        if all_results:
            fieldnames = list(all_results[0].keys())
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(all_results)
    
    print(f"\n\n汇总结果保存到: {summary_path}")
    print("=" * 70)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())







