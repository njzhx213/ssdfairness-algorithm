#!/usr/bin/env python3
"""
综合 Trace 生成器 - 用于测试损耗均衡的各种模式

生成以下工作负载模式:
1. 均匀冷数据 (Uniform Cold) - 随机地址, 均匀分布
2. 热点数据 (Hot Spot) - 少量地址频繁访问
3. 顺序写入 (Sequential) - 连续地址
4. 时间局部性 (Temporal Locality) - 最近访问的地址更可能再次访问
5. 空间局部性 (Spatial Locality) - 相邻地址倾向于一起访问
6. Zipf 分布 - 符合真实世界访问模式
7. 冷热混合 (Mixed Hot/Cold) - 部分用户热, 部分冷
8. 突发工作负载 (Bursty) - 周期性突发

使用方法:
  python scripts/generate_comprehensive_traces.py [--output-dir DIR]
"""

import csv
import random
import math
import os
from pathlib import Path
from typing import List, Dict


def write_trace(rows: List[Dict], path: str, description: str = ""):
    """写入 trace 文件"""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    rows_sorted = sorted(rows, key=lambda r: (r["timestamp"], r["user_id"]))
    
    with open(path, 'w', newline='') as f:
        writer = csv.DictWriter(
            f, fieldnames=["timestamp", "process_id", "user_id", "type", "address", "size"]
        )
        writer.writeheader()
        writer.writerows(rows_sorted)
    
    total_bytes = sum(r["size"] for r in rows)
    writes = sum(1 for r in rows if r["type"] == "WRITE")
    reads = len(rows) - writes
    
    print(f"  生成: {Path(path).name}")
    print(f"    请求数: {len(rows)}, 读: {reads}, 写: {writes}")
    print(f"    总字节: {total_bytes / (1024*1024):.1f} MB")
    if description:
        print(f"    说明: {description}")


def gen_uniform_cold(num_requests: int = 50000, num_users: int = 4, 
                     rng: random.Random = None) -> List[Dict]:
    """均匀冷数据 - 随机地址, 均匀分布"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    for i in range(num_requests):
        uid = i % num_users
        # 大范围随机地址
        addr = rng.randint(0, 10_000_000) * 4096
        
        rows.append({
            "timestamp": ts,
            "process_id": f"cold_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(10, 100)
    
    return rows


def gen_hot_spot(num_requests: int = 50000, num_users: int = 4,
                 hot_ratio: float = 0.8, rng: random.Random = None) -> List[Dict]:
    """热点数据 - 80% 访问集中在少量地址"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    # 每用户一个热点地址
    hot_addrs = {uid: uid * 0x10000000 for uid in range(num_users)}
    
    for i in range(num_requests):
        uid = i % num_users
        
        if rng.random() < hot_ratio:
            # 热点访问
            addr = hot_addrs[uid]
        else:
            # 冷访问
            addr = hot_addrs[uid] + rng.randint(1, 10000) * 4096
        
        rows.append({
            "timestamp": ts,
            "process_id": f"hot_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(1, 20)
    
    return rows


def gen_sequential(num_requests: int = 50000, num_users: int = 4,
                   rng: random.Random = None) -> List[Dict]:
    """顺序写入 - 连续地址"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    # 每用户独立的地址空间
    user_offsets = {uid: uid * 0x100000000 for uid in range(num_users)}
    user_cursors = {uid: 0 for uid in range(num_users)}
    
    for i in range(num_requests):
        uid = i % num_users
        
        addr = user_offsets[uid] + user_cursors[uid] * 4096
        user_cursors[uid] += 1
        
        rows.append({
            "timestamp": ts,
            "process_id": f"seq_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += 10
    
    return rows


def gen_temporal_locality(num_requests: int = 50000, num_users: int = 4,
                          reuse_prob: float = 0.7, rng: random.Random = None) -> List[Dict]:
    """时间局部性 - 最近访问的地址更可能再次访问"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    # 每用户维护最近访问的地址 (LRU-like)
    recent_addrs = {uid: [] for uid in range(num_users)}
    max_recent = 100
    
    for i in range(num_requests):
        uid = i % num_users
        
        if recent_addrs[uid] and rng.random() < reuse_prob:
            # 重用最近的地址 (偏向更近的)
            idx = int(rng.expovariate(0.1)) % len(recent_addrs[uid])
            addr = recent_addrs[uid][-(idx + 1)]
        else:
            # 新地址
            addr = uid * 0x100000000 + rng.randint(0, 1_000_000) * 4096
            recent_addrs[uid].append(addr)
            if len(recent_addrs[uid]) > max_recent:
                recent_addrs[uid].pop(0)
        
        rows.append({
            "timestamp": ts,
            "process_id": f"temporal_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(5, 50)
    
    return rows


def gen_spatial_locality(num_requests: int = 50000, num_users: int = 4,
                         locality_range: int = 64, rng: random.Random = None) -> List[Dict]:
    """空间局部性 - 相邻地址倾向于一起访问"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    # 每用户当前的 "工作区" 基地址
    work_bases = {uid: uid * 0x100000000 + rng.randint(0, 100000) * 4096 
                  for uid in range(num_users)}
    
    for i in range(num_requests):
        uid = i % num_users
        
        # 80% 在工作区内, 20% 切换工作区
        if rng.random() < 0.8:
            offset = rng.randint(0, locality_range - 1) * 4096
            addr = work_bases[uid] + offset
        else:
            # 切换工作区
            work_bases[uid] = uid * 0x100000000 + rng.randint(0, 100000) * 4096
            addr = work_bases[uid]
        
        rows.append({
            "timestamp": ts,
            "process_id": f"spatial_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(5, 30)
    
    return rows


def gen_zipf(num_requests: int = 50000, num_users: int = 4,
             alpha: float = 1.0, address_space: int = 100000,
             rng: random.Random = None) -> List[Dict]:
    """Zipf 分布 - 符合真实世界访问模式"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    # 预计算 Zipf 权重
    weights = [1.0 / ((i + 1) ** alpha) for i in range(address_space)]
    total_weight = sum(weights)
    cum_weights = []
    cum = 0
    for w in weights:
        cum += w / total_weight
        cum_weights.append(cum)
    
    def sample_zipf():
        r = rng.random()
        for i, cw in enumerate(cum_weights):
            if r < cw:
                return i
        return address_space - 1
    
    for i in range(num_requests):
        uid = i % num_users
        
        # Zipf 采样
        addr_idx = sample_zipf()
        addr = uid * 0x100000000 + addr_idx * 4096
        
        rows.append({
            "timestamp": ts,
            "process_id": f"zipf_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(5, 50)
    
    return rows


def gen_mixed_hot_cold(num_requests: int = 50000, num_users: int = 4,
                       hot_users: int = 2, rng: random.Random = None) -> List[Dict]:
    """冷热混合 - 部分用户热, 部分冷"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    hot_user_set = set(range(hot_users))
    hot_addrs = {uid: uid * 0x10000000 for uid in hot_user_set}
    
    for i in range(num_requests):
        uid = i % num_users
        
        if uid in hot_user_set:
            # 热用户: 90% 热点
            if rng.random() < 0.9:
                addr = hot_addrs[uid]
            else:
                addr = hot_addrs[uid] + rng.randint(1, 100) * 4096
        else:
            # 冷用户: 完全随机
            addr = uid * 0x100000000 + rng.randint(0, 1_000_000) * 4096
        
        rows.append({
            "timestamp": ts,
            "process_id": f"mixed_user{uid}",
            "user_id": uid,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(5, 30)
    
    return rows


def gen_bursty(num_requests: int = 50000, num_users: int = 4,
               burst_size: int = 100, burst_interval: int = 500,
               rng: random.Random = None) -> List[Dict]:
    """突发工作负载 - 周期性突发"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    burst_addrs = {uid: uid * 0x10000000 for uid in range(num_users)}
    
    request_count = 0
    while request_count < num_requests:
        # 正常阶段
        for _ in range(burst_interval):
            if request_count >= num_requests:
                break
            uid = rng.randint(0, num_users - 1)
            addr = uid * 0x100000000 + rng.randint(0, 100000) * 4096
            
            rows.append({
                "timestamp": ts,
                "process_id": f"normal_user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
            ts += rng.randint(10, 50)
            request_count += 1
        
        # 突发阶段
        burst_uid = (request_count // burst_interval) % num_users
        for _ in range(burst_size):
            if request_count >= num_requests:
                break
            
            rows.append({
                "timestamp": ts,
                "process_id": f"burst_user{burst_uid}",
                "user_id": burst_uid,
                "type": "WRITE",
                "address": hex(burst_addrs[burst_uid]),
                "size": 4096,
            })
            ts += 1  # 高频突发
            request_count += 1
    
    return rows


def gen_mixed_read_write(num_requests: int = 50000, num_users: int = 4,
                         read_ratio: float = 0.7, rng: random.Random = None) -> List[Dict]:
    """混合读写 - 测试读取负载均衡"""
    if rng is None:
        rng = random.Random(42)
    
    rows = []
    ts = 0
    
    for i in range(num_requests):
        uid = i % num_users
        addr = uid * 0x100000000 + rng.randint(0, 100000) * 4096
        op = "READ" if rng.random() < read_ratio else "WRITE"
        
        rows.append({
            "timestamp": ts,
            "process_id": f"rw_user{uid}",
            "user_id": uid,
            "type": op,
            "address": hex(addr),
            "size": 4096,
        })
        ts += rng.randint(5, 30)
    
    return rows


def main():
    import argparse
    parser = argparse.ArgumentParser(description="生成综合测试 traces")
    parser.add_argument("--output-dir", default="traces/comprehensive",
                        help="输出目录")
    parser.add_argument("--num-requests", type=int, default=50000,
                        help="每个 trace 的请求数")
    parser.add_argument("--num-users", type=int, default=4,
                        help="用户数")
    parser.add_argument("--seed", type=int, default=42,
                        help="随机种子")
    args = parser.parse_args()
    
    rng = random.Random(args.seed)
    out_dir = Path(args.output_dir)
    
    print("=" * 60)
    print("      综合 Trace 生成器")
    print("=" * 60)
    print(f"输出目录: {out_dir}")
    print(f"请求数/trace: {args.num_requests}")
    print(f"用户数: {args.num_users}")
    print()
    
    generators = [
        ("uniform_cold", gen_uniform_cold, "均匀冷数据 - 随机地址"),
        ("hot_spot", gen_hot_spot, "热点数据 - 80%集中访问"),
        ("sequential", gen_sequential, "顺序写入 - 连续地址"),
        ("temporal_locality", gen_temporal_locality, "时间局部性 - 70%重用"),
        ("spatial_locality", gen_spatial_locality, "空间局部性 - 64页工作区"),
        ("zipf", gen_zipf, "Zipf分布 - α=1.0"),
        ("mixed_hot_cold", gen_mixed_hot_cold, "冷热混合 - 2热2冷用户"),
        ("bursty", gen_bursty, "突发负载 - 周期性高频"),
        ("mixed_read_write", gen_mixed_read_write, "混合读写 - 70%读"),
    ]
    
    for name, gen_func, desc in generators:
        print(f"\n[{name}]")
        rows = gen_func(num_requests=args.num_requests, 
                        num_users=args.num_users, rng=rng)
        write_trace(rows, str(out_dir / f"{name}.csv"), desc)
    
    print()
    print("=" * 60)
    print("生成完成！")
    print(f"共生成 {len(generators)} 个 traces")
    print("=" * 60)


if __name__ == "__main__":
    main()

