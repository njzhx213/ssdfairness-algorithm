#!/usr/bin/env python3
"""
生成对抗性 (Adversarial) 损耗测试 traces

场景:
1. 定向损耗攻击 - 恶意用户反复写入相同地址加速块失效
2. 冷热翻转攻击 - 伪装冷数据后突然变热，欺骗分类器
3. GC 碎片攻击 - 设计模式最大化垃圾回收开销
4. 公平性利用攻击 - 利用调度器漏洞获取不公平资源
5. SSD 寿命攻击 - 最大化整体损耗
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


def gen_targeted_wear_attack(out_dir: Path, rng: random.Random):
    """
    攻击1: 定向损耗攻击
    
    恶意用户 (user3) 反复写入同一地址，试图加速该块失效
    正常用户 (user0-2) 正常使用
    """
    rows = []
    
    # 攻击者的目标地址 (试图磨损这个块)
    attack_addr = 0xDEAD0000
    
    ts = 0
    for i in range(10000):
        # 正常用户: 随机写入
        for uid in range(3):
            addr = uid * (1 << 40) + rng.randint(0, 10000) * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"normal{uid}",
                "user_id": uid,
                "type": "WRITE" if rng.random() < 0.5 else "READ",
                "address": hex(addr),
                "size": 4096,
            })
        
        # 攻击者: 疯狂写入同一地址
        for _ in range(10):  # 10倍写入频率
            rows.append({
                "timestamp": ts,
                "process_id": "attacker",
                "user_id": 3,
                "type": "WRITE",
                "address": hex(attack_addr),
                "size": 4096,
            })
        
        ts += rng.randint(1, 5)
    
    write_trace(rows, out_dir / "adv_targeted_wear.csv",
                "定向损耗: 攻击者10倍频率写入同一地址")


def gen_hot_cold_flip_attack(out_dir: Path, rng: random.Random):
    """
    攻击2: 冷热翻转攻击
    
    攻击者先发送大量"冷"写入(伪装成冷数据)
    然后突然切换到"热"模式，欺骗调度器的冷热分类
    """
    rows = []
    
    # 攻击者的地址池
    cold_addrs = [0xC01D0000 + i * 4096 for i in range(1000)]
    hot_addr = 0x40700000
    
    ts = 0
    
    # Phase 1: 冷阶段 (伪装)
    print("  Phase 1: 冷数据伪装...")
    for i in range(5000):
        # 正常用户
        for uid in range(3):
            addr = uid * (1 << 40) + rng.randint(0, 1000) * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
        
        # 攻击者: 分散写入 (看起来很冷)
        addr = rng.choice(cold_addrs)
        rows.append({
            "timestamp": ts,
            "process_id": "attacker",
            "user_id": 3,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        
        ts += rng.randint(50, 100)  # 低频
    
    # Phase 2: 突然变热
    print("  Phase 2: 突然切换到热模式...")
    for i in range(5000):
        # 正常用户继续正常
        for uid in range(3):
            addr = uid * (1 << 40) + rng.randint(0, 1000) * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
        
        # 攻击者: 突然高频写入同一地址
        for _ in range(5):
            rows.append({
                "timestamp": ts,
                "process_id": "attacker",
                "user_id": 3,
                "type": "WRITE",
                "address": hex(hot_addr),
                "size": 4096,
            })
        
        ts += rng.randint(1, 5)  # 高频
    
    write_trace(rows, out_dir / "adv_hot_cold_flip.csv",
                "冷热翻转: 先伪装冷数据，再突然变热")


def gen_gc_fragmentation_attack(out_dir: Path, rng: random.Random):
    """
    攻击3: GC 碎片攻击
    
    攻击者写入后立即使数据无效，创建大量碎片
    增加垃圾回收开销，降低整体性能
    """
    rows = []
    
    # 攻击者使用固定的小地址范围，反复覆盖
    attack_base = 0x9C000000
    
    ts = 0
    for i in range(10000):
        # 正常用户
        for uid in range(3):
            addr = uid * (1 << 40) + i * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
        
        # 攻击者: 写入 -> 立即覆盖 (创建无效页)
        # 使用循环覆盖模式
        slot = i % 100  # 只使用100个槽位
        addr = attack_base + slot * 4096
        
        # 写入两次同一地址 (第一次变无效)
        rows.append({
            "timestamp": ts,
            "process_id": "gc_attacker",
            "user_id": 3,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        rows.append({
            "timestamp": ts + 1,
            "process_id": "gc_attacker",
            "user_id": 3,
            "type": "WRITE",
            "address": hex(addr),
            "size": 4096,
        })
        
        ts += rng.randint(2, 10)
    
    write_trace(rows, out_dir / "adv_gc_fragmentation.csv",
                "GC碎片: 反复覆盖创建无效页，增加GC开销")


def gen_fairness_exploit(out_dir: Path, rng: random.Random):
    """
    攻击4: 公平性利用攻击
    
    攻击者分析调度器行为，伪装成"受害者"获取更多资源
    - 发送少量读请求 (提高read ratio)
    - 然后突发大量写请求
    """
    rows = []
    
    ts = 0
    for batch in range(100):  # 100个批次
        # 正常用户: 持续均匀负载
        for _ in range(100):
            for uid in range(3):
                addr = uid * (1 << 40) + rng.randint(0, 10000) * 4096
                rows.append({
                    "timestamp": ts,
                    "process_id": f"user{uid}",
                    "user_id": uid,
                    "type": "READ" if rng.random() < 0.5 else "WRITE",
                    "address": hex(addr),
                    "size": 4096,
                })
            ts += rng.randint(1, 5)
        
        # 攻击者: 先发读 (提升优先级)
        for _ in range(20):
            rows.append({
                "timestamp": ts,
                "process_id": "exploiter",
                "user_id": 3,
                "type": "READ",
                "address": hex(rng.randint(0, 10000) * 4096),
                "size": 4096,
            })
            ts += 1
        
        # 然后突发大写入 (利用高优先级)
        for _ in range(50):
            rows.append({
                "timestamp": ts,
                "process_id": "exploiter",
                "user_id": 3,
                "type": "WRITE",
                "address": hex(0xE0010000 + rng.randint(0, 100) * 4096),
                "size": 65536,  # 大请求
            })
            ts += 1
    
    write_trace(rows, out_dir / "adv_fairness_exploit.csv",
                "公平性利用: 先读提升优先级，再突发大写入")


def gen_lifetime_attack(out_dir: Path, rng: random.Random):
    """
    攻击5: SSD 寿命攻击
    
    最大化整体损耗:
    - 大量小写入 (增加写放大)
    - 随机地址 (阻止合并)
    - 不可压缩数据模式
    """
    rows = []
    
    ts = 0
    for i in range(50000):
        # 正常用户: 正常模式
        if i % 10 == 0:
            for uid in range(3):
                addr = uid * (1 << 40) + (i // 10) * 4096
                rows.append({
                    "timestamp": ts,
                    "process_id": f"user{uid}",
                    "user_id": uid,
                    "type": "WRITE",
                    "address": hex(addr),
                    "size": 4096,
                })
        
        # 攻击者: 最大化损耗
        # 策略: 小请求 + 随机地址 = 最大写放大
        addr = 3 * (1 << 40) + rng.randint(0, 1000000) * 512  # 512B 对齐的随机地址
        rows.append({
            "timestamp": ts,
            "process_id": "lifetime_attacker",
            "user_id": 3,
            "type": "WRITE",
            "address": hex(addr),
            "size": 512,  # 最小写入
        })
        
        ts += rng.randint(1, 3)
    
    write_trace(rows, out_dir / "adv_lifetime_attack.csv",
                "寿命攻击: 小随机写入最大化写放大")


def main():
    rng = random.Random(42)
    out_dir = Path("traces/adversarial")
    
    print("=" * 60)
    print("     对抗性损耗测试 Trace 生成器")
    print("=" * 60)
    print()
    
    print("1. 定向损耗攻击")
    gen_targeted_wear_attack(out_dir, rng)
    print()
    
    print("2. 冷热翻转攻击")
    gen_hot_cold_flip_attack(out_dir, rng)
    print()
    
    print("3. GC 碎片攻击")
    gen_gc_fragmentation_attack(out_dir, rng)
    print()
    
    print("4. 公平性利用攻击")
    gen_fairness_exploit(out_dir, rng)
    print()
    
    print("5. SSD 寿命攻击")
    gen_lifetime_attack(out_dir, rng)
    
    print()
    print("=" * 60)
    print("对抗性 traces 生成完成！")
    print()
    print("测试建议:")
    print("  1. 比较 wear-aware 与普通调度器在攻击下的表现")
    print("  2. 检查损耗分布是否被攻击者操纵")
    print("  3. 验证公平性是否被利用")
    print("  4. 评估防御机制的有效性")
    print("=" * 60)


if __name__ == "__main__":
    main()

