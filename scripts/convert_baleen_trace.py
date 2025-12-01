#!/usr/bin/env python3
"""
将 Meta Baleen/Tectonic traces 转换为我们的格式

下载地址: https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/
推荐: storage_0.1.tar.gz (15MB 压缩, 76MB 解压)

Baleen 格式:
  block_id, byte_offset, io_size, time, op, user_namespace, user_name, ...

我们的格式:
  timestamp, process_id, user_id, type, address, size

使用方法:
  python scripts/convert_baleen_trace.py <input_trace> <output_csv> [--sample 0.1]
"""

import sys
import csv
import os
from pathlib import Path
from collections import defaultdict


# Baleen 操作类型映射
OP_MAP = {
    1: "READ",   # GET_TEMP
    2: "READ",   # GET_PERM
    3: "WRITE",  # PUT_TEMP
    4: "WRITE",  # PUT_PERM
    5: "READ",   # GET_NOT_INIT
    6: "WRITE",  # PUT_NOT_INIT
    100: "READ", # UNKNOWN -> default to READ
}


def parse_baleen_line(line: str, header: list = None):
    """解析 Baleen trace 行"""
    parts = line.strip().split()
    if len(parts) < 7:
        return None
    
    try:
        block_id = int(parts[0])
        byte_offset = int(parts[1])
        io_size = int(parts[2])
        timestamp = float(parts[3])
        op_code = int(parts[4])
        user_namespace = int(parts[5])
        user_name = int(parts[6])
        
        return {
            "block_id": block_id,
            "byte_offset": byte_offset,
            "io_size": io_size,
            "timestamp": timestamp,
            "op_code": op_code,
            "user_namespace": user_namespace,
            "user_name": user_name,
        }
    except (ValueError, IndexError):
        return None


def convert_trace(input_path: str, output_path: str, sample_rate: float = 1.0, 
                  max_requests: int = None):
    """转换 Baleen trace 到我们的格式"""
    
    # 用户映射 (namespace:name -> user_id)
    user_map = {}
    next_user_id = 0
    
    rows = []
    line_count = 0
    skipped = 0
    
    print(f"读取 Baleen trace: {input_path}")
    
    with open(input_path, 'r') as f:
        for line in f:
            line_count += 1
            
            # 跳过空行和注释
            if not line.strip() or line.startswith('#'):
                continue
            
            # 采样
            if sample_rate < 1.0:
                import random
                if random.random() > sample_rate:
                    continue
            
            parsed = parse_baleen_line(line)
            if not parsed:
                skipped += 1
                continue
            
            # 用户映射
            user_key = f"{parsed['user_namespace']}:{parsed['user_name']}"
            if user_key not in user_map:
                user_map[user_key] = next_user_id
                next_user_id += 1
            user_id = user_map[user_key]
            
            # 计算逻辑地址 (block_id * block_size + offset)
            # Baleen 使用 4MB blocks
            BLOCK_SIZE = 4 * 1024 * 1024  # 4MB
            address = parsed['block_id'] * BLOCK_SIZE + parsed['byte_offset']
            
            # 转换操作类型
            op_type = OP_MAP.get(parsed['op_code'], "READ")
            
            # 转换时间戳 (秒 -> 微秒)
            timestamp_us = int(parsed['timestamp'] * 1_000_000)
            
            rows.append({
                "timestamp": timestamp_us,
                "process_id": user_key,
                "user_id": user_id,
                "type": op_type,
                "address": hex(address),
                "size": parsed['io_size'],
            })
            
            if max_requests and len(rows) >= max_requests:
                break
            
            if line_count % 100000 == 0:
                print(f"  处理了 {line_count} 行, 转换了 {len(rows)} 条请求...")
    
    print(f"总计: {line_count} 行, 跳过 {skipped}, 转换 {len(rows)} 条请求")
    print(f"用户数: {len(user_map)}")
    
    # 按时间排序
    rows.sort(key=lambda r: r['timestamp'])
    
    # 归一化时间戳 (从 0 开始)
    if rows:
        min_ts = rows[0]['timestamp']
        for row in rows:
            row['timestamp'] -= min_ts
    
    # 写入输出
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, 'w', newline='') as f:
        writer = csv.DictWriter(f, 
            fieldnames=["timestamp", "process_id", "user_id", "type", "address", "size"])
        writer.writeheader()
        writer.writerows(rows)
    
    print(f"输出: {output_path}")
    
    # 统计
    reads = sum(1 for r in rows if r['type'] == 'READ')
    writes = len(rows) - reads
    total_bytes = sum(r['size'] for r in rows)
    
    print(f"\n统计:")
    print(f"  请求数: {len(rows)}")
    print(f"  读: {reads} ({100*reads/len(rows):.1f}%)")
    print(f"  写: {writes} ({100*writes/len(rows):.1f}%)")
    print(f"  总字节: {total_bytes / (1024*1024):.1f} MB")
    print(f"  用户数: {len(user_map)}")
    
    return len(rows)


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        print("\n用法: python convert_baleen_trace.py <input> <output> [--sample RATE] [--max N]")
        print("\n示例:")
        print("  python scripts/convert_baleen_trace.py storage/Region1/full_0_0.1.trace traces/baleen_region1.csv")
        print("  python scripts/convert_baleen_trace.py storage/Region1/full_0_0.1.trace traces/baleen_sample.csv --sample 0.1 --max 50000")
        sys.exit(1)
    
    input_path = sys.argv[1]
    output_path = sys.argv[2]
    
    sample_rate = 1.0
    max_requests = None
    
    # 解析可选参数
    i = 3
    while i < len(sys.argv):
        if sys.argv[i] == '--sample' and i + 1 < len(sys.argv):
            sample_rate = float(sys.argv[i + 1])
            i += 2
        elif sys.argv[i] == '--max' and i + 1 < len(sys.argv):
            max_requests = int(sys.argv[i + 1])
            i += 2
        else:
            i += 1
    
    if not os.path.exists(input_path):
        print(f"错误: 输入文件不存在: {input_path}")
        print(f"\n请先下载 Baleen traces:")
        print(f"  wget https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/storage_0.1.tar.gz")
        print(f"  tar -xzf storage_0.1.tar.gz")
        sys.exit(1)
    
    convert_trace(input_path, output_path, sample_rate, max_requests)


if __name__ == "__main__":
    main()

