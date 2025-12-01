#!/usr/bin/env python3
"""
生成用于测试损耗均衡调度器的 traces

场景:
1. 热数据场景 - 少量地址频繁写入
2. 冷数据场景 - 大量地址均匀写入
3. 混合场景 - 冷热数据混合
4. 写入倾斜场景 - 模拟真实 SSD 损耗不均
"""

import csv
import random
from pathlib import Path


def write_trace(rows, path, description=""):
    """写入 trace 文件"""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows_sorted = sorted(rows, key=lambda r: (r["timestamp"], r["user_id"]))
    
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "process_id", "user_id", "type", "address", "size"]
        )
        writer.writeheader()
        writer.writerows(rows_sorted)
    
    total_bytes = sum(r["size"] for r in rows)
    writes = sum(1 for r in rows if r["type"] == "WRITE")
    print(f"生成: {path.name}")
    print(f"  请求数: {len(rows)}, 写入: {writes}, 总字节: {total_bytes/(1024*1024):.1f}MB")
    if description:
        print(f"  说明: {description}")


def gen_hot_data_trace(out_dir: Path, rng: random.Random):
    """热数据场景 - 少量地址频繁写入"""
    rows = []
    
    # 4 用户, 每用户一个热点地址
    hot_addrs = [0x1000000 * uid for uid in range(4)]
    
    ts = 0
    for _ in range(5000):
        for uid in range(4):
            # 80% 的写入集中在热点地址
            if rng.random() < 0.8:
                addr = hot_addrs[uid]
            else:
                addr = hot_addrs[uid] + rng.randint(1, 1000) * 4096
            
            rows.append({
                "timestamp": ts,
                "process_id": f"hot_user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
            ts += rng.randint(1, 10)
    
    write_trace(rows, out_dir / "wear_hot_data.csv", 
                "热数据: 80%写入集中在4个热点地址")


def gen_cold_data_trace(out_dir: Path, rng: random.Random):
    """冷数据场景 - 大量地址均匀写入"""
    rows = []
    
    ts = 0
    for _ in range(5000):
        for uid in range(4):
            # 地址随机分布在很大的范围
            addr = uid * (1 << 40) + rng.randint(0, 1000000) * 4096
            
            rows.append({
                "timestamp": ts,
                "process_id": f"cold_user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
            ts += rng.randint(5, 20)
    
    write_trace(rows, out_dir / "wear_cold_data.csv",
                "冷数据: 写入均匀分布在大范围地址")


def gen_mixed_trace(out_dir: Path, rng: random.Random):
    """混合场景 - 2个热用户 + 2个冷用户"""
    rows = []
    
    # 用户0,1是热用户 (频繁写入少量地址)
    # 用户2,3是冷用户 (偶尔写入大量地址)
    hot_addrs = {0: 0x1000000, 1: 0x2000000}
    
    ts = 0
    for _ in range(5000):
        # 热用户: 高频写入
        for uid in [0, 1]:
            if rng.random() < 0.9:
                addr = hot_addrs[uid]
            else:
                addr = hot_addrs[uid] + rng.randint(1, 100) * 4096
            
            rows.append({
                "timestamp": ts,
                "process_id": f"hot{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
        
        # 冷用户: 低频写入随机地址
        for uid in [2, 3]:
            if rng.random() < 0.3:  # 30% 概率写入
                addr = uid * (1 << 40) + rng.randint(0, 100000) * 4096
                rows.append({
                    "timestamp": ts,
                    "process_id": f"cold{uid}",
                    "user_id": uid,
                    "type": "WRITE",
                    "address": hex(addr),
                    "size": 4096,
                })
        
        ts += rng.randint(1, 5)
    
    write_trace(rows, out_dir / "wear_mixed.csv",
                "混合: 用户0,1热写入 + 用户2,3冷写入")


def gen_skewed_trace(out_dir: Path, rng: random.Random):
    """写入倾斜场景 - 模拟真实损耗不均"""
    rows = []
    
    # 用户0: 大量小写入 (日志)
    # 用户1: 少量大写入 (备份)
    # 用户2: 读为主, 少量写入
    # 用户3: 突发写入
    
    ts = 0
    for i in range(10000):
        # 用户0: 持续小写入
        addr = 0x1000000 + (i % 100) * 4096
        rows.append({
            "timestamp": ts,
            "process_id": "logger",
            "user_id": 0,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        
        # 用户1: 每100个请求一次大写入
        if i % 100 == 0:
            addr = 0x2000000 + (i // 100) * 262144
            rows.append({
                "timestamp": ts,
                "process_id": "backup",
                "user_id": 1,
                "type": "WRITE",
                "address": hex(addr),
                "size": 262144,
            })
        
        # 用户2: 主要读, 偶尔写
        op = "READ" if rng.random() < 0.9 else "WRITE"
        addr = 0x3000000 + rng.randint(0, 10000) * 4096
        rows.append({
            "timestamp": ts,
            "process_id": "reader",
            "user_id": 2,
            "type": op,
            "address": hex(addr),
            "size": 4096,
        })
        
        # 用户3: 突发写入 (每1000个请求突发100个)
        if 1000 <= i % 1100 < 1100:
            addr = 0x4000000 + (i % 100) * 4096
            rows.append({
                "timestamp": ts,
                "process_id": "bursty",
                "user_id": 3,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
        
        ts += rng.randint(1, 5)
    
    write_trace(rows, out_dir / "wear_skewed.csv",
                "倾斜: 日志用户 + 备份用户 + 读用户 + 突发用户")


def main():
    rng = random.Random(42)
    out_dir = Path("traces/wear")
    
    print("=" * 60)
    print("     损耗均衡测试 Trace 生成器")
    print("=" * 60)
    print()
    
    gen_hot_data_trace(out_dir, rng)
    print()
    
    gen_cold_data_trace(out_dir, rng)
    print()
    
    gen_mixed_trace(out_dir, rng)
    print()
    
    gen_skewed_trace(out_dir, rng)
    
    print()
    print("=" * 60)
    print("生成完成！")
    print("=" * 60)


if __name__ == "__main__":
    main()

