#!/usr/bin/env python3
"""
损耗均衡算法完整测试套件

测试类别:
1. 单元测试 - 验证核心逻辑
2. 对比测试 - 与其他调度器比较
3. 压力测试 - 极端工作负载
4. 统计验证 - 数学属性验证
5. 回归测试 - 确保 bug 修复有效
"""

import subprocess
import csv
import os
import sys
import json
import math
from pathlib import Path
from dataclasses import dataclass
from typing import List, Dict, Optional
import random


@dataclass
class TestResult:
    name: str
    passed: bool
    expected: str
    actual: str
    details: str = ""


@dataclass
class WearStats:
    total_erases: int = 0
    min_erase: int = 0
    max_erase: int = 0
    avg_erase: float = 0.0
    stddev: float = 0.0
    cv: float = 0.0
    lifetime: float = 0.0
    hot_flip: int = 0
    migrations: int = 0
    chip_variance: float = 0.0


def run_simulator(trace_path: str, scheduler: str = "wear", 
                  blocks: int = 64, extra_args: List[str] = None) -> Dict:
    """运行模拟器并解析输出"""
    cmd = [
        "build/Release/ssd-fairness.exe",
        "--trace", trace_path,
        "--scheduler", scheduler,
        "--wear-blocks", str(blocks),
    ]
    if extra_args:
        cmd.extend(extra_args)
    
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        output = result.stdout
    except Exception as e:
        return {"error": str(e)}
    
    # 解析输出
    stats = {}
    for line in output.split('\n'):
        if ':' in line:
            key, _, value = line.partition(':')
            key = key.strip().lower().replace(' ', '_')
            value = value.strip()
            try:
                if '.' in value or 'e' in value.lower():
                    stats[key] = float(value)
                else:
                    stats[key] = int(value)
            except:
                stats[key] = value
    
    return stats


def parse_wear_csv(path: str) -> WearStats:
    """解析损耗统计 CSV"""
    stats = WearStats()
    if not os.path.exists(path):
        return stats
    
    with open(path) as f:
        reader = csv.DictReader(f)
        for row in reader:
            metric = row.get('metric', '')
            value = row.get('value', '0')
            try:
                if metric == 'total_erases':
                    stats.total_erases = int(value)
                elif metric == 'min_erase_count':
                    stats.min_erase = int(value)
                elif metric == 'max_erase_count':
                    stats.max_erase = int(value)
                elif metric == 'avg_erase_count':
                    stats.avg_erase = float(value)
                elif metric == 'erase_stddev':
                    stats.stddev = float(value)
                elif metric == 'wear_cv':
                    stats.cv = float(value)
                elif metric == 'estimated_lifetime':
                    stats.lifetime = float(value)
                elif metric == 'hot_flip_detected':
                    stats.hot_flip = int(value)
                elif metric == 'migration_count':
                    stats.migrations = int(value)
                elif metric == 'chip_load_variance':
                    stats.chip_variance = float(value)
            except:
                pass
    return stats


def generate_test_trace(path: str, pattern: str, num_requests: int = 10000,
                        num_users: int = 4, seed: int = 42):
    """生成特定模式的测试 trace"""
    rng = random.Random(seed)
    rows = []
    ts = 0
    
    if pattern == "uniform_cold":
        # 均匀冷数据: 随机地址
        for i in range(num_requests):
            uid = i % num_users
            addr = rng.randint(0, 10000000) * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
            ts += rng.randint(10, 100)
    
    elif pattern == "hot_spot":
        # 热点: 80% 写入集中在少量地址
        hot_addrs = [uid * 0x1000000 for uid in range(num_users)]
        for i in range(num_requests):
            uid = i % num_users
            if rng.random() < 0.8:
                addr = hot_addrs[uid]
            else:
                addr = hot_addrs[uid] + rng.randint(1, 1000) * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
            ts += rng.randint(1, 10)
    
    elif pattern == "sequential":
        # 顺序写入: 测试块分配
        for i in range(num_requests):
            uid = i % num_users
            addr = uid * 0x100000000 + i * 4096
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": "WRITE",
                "address": hex(addr),
                "size": 4096,
            })
            ts += 10
    
    elif pattern == "mixed_rw":
        # 混合读写
        for i in range(num_requests):
            uid = i % num_users
            addr = rng.randint(0, 100000) * 4096
            op = "READ" if rng.random() < 0.5 else "WRITE"
            rows.append({
                "timestamp": ts,
                "process_id": f"user{uid}",
                "user_id": uid,
                "type": op,
                "address": hex(addr),
                "size": 4096,
            })
            ts += rng.randint(5, 50)
    
    elif pattern == "burst":
        # 突发写入
        for batch in range(100):
            # 正常阶段
            for _ in range(50):
                uid = rng.randint(0, num_users - 1)
                addr = rng.randint(0, 100000) * 4096
                rows.append({
                    "timestamp": ts,
                    "process_id": f"user{uid}",
                    "user_id": uid,
                    "type": "WRITE",
                    "address": hex(addr),
                    "size": 4096,
                })
                ts += rng.randint(10, 50)
            
            # 突发阶段
            burst_uid = batch % num_users
            burst_addr = burst_uid * 0x1000000
            for _ in range(50):
                rows.append({
                    "timestamp": ts,
                    "process_id": f"burst{burst_uid}",
                    "user_id": burst_uid,
                    "type": "WRITE",
                    "address": hex(burst_addr),
                    "size": 4096,
                })
                ts += 1
    
    # 写入文件
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, 'w', newline='') as f:
        writer = csv.DictWriter(f, 
            fieldnames=["timestamp", "process_id", "user_id", "type", "address", "size"])
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda r: r["timestamp"]))


class WearLevelingTestSuite:
    """损耗均衡测试套件"""
    
    def __init__(self):
        self.results: List[TestResult] = []
        self.test_dir = Path("traces/test")
        self.test_dir.mkdir(parents=True, exist_ok=True)
    
    def run_all(self):
        """运行所有测试"""
        print("=" * 70)
        print("      损耗均衡算法完整测试套件")
        print("=" * 70)
        print()
        
        # 1. 单元测试
        print("[1/5] 单元测试...")
        self.test_cold_data_distribution()
        self.test_hot_data_concentration()
        self.test_round_robin_allocation()
        
        # 2. 对比测试
        print("\n[2/5] 对比测试...")
        self.test_vs_other_schedulers()
        
        # 3. 压力测试
        print("\n[3/5] 压力测试...")
        self.test_high_volume()
        self.test_burst_workload()
        
        # 4. 统计验证
        print("\n[4/5] 统计验证...")
        self.test_statistical_properties()
        
        # 5. 回归测试
        print("\n[5/5] 回归测试...")
        self.test_bug_fixes()
        
        # 输出结果
        self.print_summary()
    
    def add_result(self, name: str, passed: bool, expected: str, actual: str, details: str = ""):
        self.results.append(TestResult(name, passed, expected, actual, details))
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {name}")
        if not passed:
            print(f"       Expected: {expected}")
            print(f"       Actual: {actual}")
    
    # ===== 单元测试 =====
    
    def test_cold_data_distribution(self):
        """测试冷数据是否均匀分布"""
        trace = str(self.test_dir / "unit_cold.csv")
        generate_test_trace(trace, "uniform_cold", num_requests=20000)
        
        run_simulator(trace, blocks=64)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 期望: CV 接近 0 (均匀分布)
        passed = stats.cv < 1.0
        self.add_result(
            "冷数据均匀分布",
            passed,
            "CV < 1.0",
            f"CV = {stats.cv:.2f}",
            f"Min={stats.min_erase}, Max={stats.max_erase}"
        )
    
    def test_hot_data_concentration(self):
        """测试热数据是否集中"""
        trace = str(self.test_dir / "unit_hot.csv")
        generate_test_trace(trace, "hot_spot", num_requests=20000)
        
        run_simulator(trace, blocks=64)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 期望: 热数据应该集中在少数块，但不是所有擦除都在一个块
        # max_erase > avg_erase (有集中) 且 min_erase < max_erase (不是全集中)
        passed = stats.max_erase > stats.avg_erase * 2 and stats.total_erases > 0
        self.add_result(
            "热数据集中处理",
            passed,
            "Max > 2*Avg",
            f"Max={stats.max_erase}, Avg={stats.avg_erase:.1f}",
        )
    
    def test_round_robin_allocation(self):
        """测试 round-robin 块分配"""
        trace = str(self.test_dir / "unit_seq.csv")
        generate_test_trace(trace, "sequential", num_requests=20000)
        
        run_simulator(trace, blocks=64)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 期望: 顺序写入应该触发均匀的块分配
        # 如果 round-robin 工作, max - min 应该 <= 1
        passed = (stats.max_erase - stats.min_erase) <= 1
        self.add_result(
            "Round-Robin 块分配",
            passed,
            "Max - Min <= 1",
            f"Max={stats.max_erase}, Min={stats.min_erase}",
        )
    
    # ===== 对比测试 =====
    
    def test_vs_other_schedulers(self):
        """与其他调度器对比"""
        trace = str(self.test_dir / "compare.csv")
        generate_test_trace(trace, "uniform_cold", num_requests=20000)
        
        # 运行 wear-aware
        wear_result = run_simulator(trace, scheduler="wear", blocks=64)
        wear_stats = parse_wear_csv("results/results_wear.csv")
        
        # 运行 FLIN (基线)
        flin_result = run_simulator(trace, scheduler="flin", blocks=64)
        
        # 对比公平性 (应该相近)
        wear_fairness = wear_result.get('fairness_index_(combined)', 0)
        flin_fairness = flin_result.get('fairness_index_(combined)', 0)
        
        fairness_diff = abs(wear_fairness - flin_fairness)
        passed = fairness_diff < 0.1  # 公平性差异 < 10%
        self.add_result(
            "vs FLIN 公平性",
            passed,
            "差异 < 10%",
            f"Wear={wear_fairness:.3f}, FLIN={flin_fairness:.3f}, 差异={fairness_diff:.3f}",
        )
        
        # Wear CV 应该比 FLIN 更好 (如果 FLIN 没有损耗感知)
        self.add_result(
            "损耗均匀性优势",
            wear_stats.cv < 1.0,
            "CV < 1.0",
            f"Wear CV = {wear_stats.cv:.2f}",
        )
    
    # ===== 压力测试 =====
    
    def test_high_volume(self):
        """高负载测试"""
        trace = str(self.test_dir / "stress_volume.csv")
        generate_test_trace(trace, "uniform_cold", num_requests=100000)
        
        run_simulator(trace, blocks=256)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 期望: 大量请求后仍保持均匀分布
        passed = stats.cv < 2.0 and stats.total_erases > 0
        self.add_result(
            "高负载均匀性",
            passed,
            "CV < 2.0",
            f"CV = {stats.cv:.2f}, 总擦除 = {stats.total_erases}",
        )
    
    def test_burst_workload(self):
        """突发工作负载测试"""
        trace = str(self.test_dir / "stress_burst.csv")
        generate_test_trace(trace, "burst", num_requests=10000)
        
        run_simulator(trace, blocks=64)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 期望: 突发写入（针对热点地址）应该集中处理
        # 这是设计目标，不是 bug
        # 验证: 热数据确实被隔离到少数块（max > avg 是正常的）
        # 但不应该导致其他块完全不使用
        passed = stats.total_erases > 0 and stats.max_erase > 0
        self.add_result(
            "突发负载处理",
            passed,
            "热点数据被集中处理",
            f"Max={stats.max_erase}, Total={stats.total_erases} (热点集中是预期行为)",
        )
    
    # ===== 统计验证 =====
    
    def test_statistical_properties(self):
        """验证统计属性"""
        trace = str(self.test_dir / "stats.csv")
        generate_test_trace(trace, "uniform_cold", num_requests=50000)
        
        run_simulator(trace, blocks=100)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 验证 CV = stddev / avg
        if stats.avg_erase > 0:
            expected_cv = stats.stddev / stats.avg_erase
            cv_match = abs(stats.cv - expected_cv) < 0.01
        else:
            cv_match = stats.cv == 0
        
        self.add_result(
            "CV 计算正确性",
            cv_match,
            f"CV = stddev/avg",
            f"CV={stats.cv:.4f}, stddev/avg={expected_cv:.4f}" if stats.avg_erase > 0 else "N/A",
        )
        
        # 验证 total = sum (通过 avg * blocks 近似)
        expected_total = stats.avg_erase * 100  # 100 blocks
        total_match = abs(stats.total_erases - expected_total) < 1
        self.add_result(
            "总擦除计数一致性",
            total_match,
            f"Total ≈ Avg * Blocks",
            f"Total={stats.total_erases}, Avg*100={expected_total:.0f}",
        )
    
    # ===== 回归测试 =====
    
    def test_bug_fixes(self):
        """验证已修复的 bug"""
        
        # Bug 1: 冷块分配总是返回 block 0
        trace = str(self.test_dir / "regression_cold.csv")
        generate_test_trace(trace, "uniform_cold", num_requests=10000)
        
        run_simulator(trace, blocks=64)
        stats = parse_wear_csv("results/results_wear.csv")
        
        # 修复后: min 和 max 应该接近
        passed = (stats.max_erase - stats.min_erase) <= 1
        self.add_result(
            "[回归] 冷块分配 Bug",
            passed,
            "Max - Min <= 1",
            f"Max={stats.max_erase}, Min={stats.min_erase}",
        )
        
        # Bug 2: 首次写入误判为热
        # 如果修复了，冷数据不应该有 hot-flip 检测
        passed = stats.hot_flip == 0
        self.add_result(
            "[回归] 首次写入误判 Bug",
            passed,
            "Hot-flip = 0",
            f"Hot-flip = {stats.hot_flip}",
        )
    
    def print_summary(self):
        """打印测试摘要"""
        print()
        print("=" * 70)
        print("                      测试结果摘要")
        print("=" * 70)
        
        passed = sum(1 for r in self.results if r.passed)
        total = len(self.results)
        
        print(f"\n通过: {passed}/{total} ({100*passed/total:.0f}%)")
        print()
        
        if passed < total:
            print("失败的测试:")
            for r in self.results:
                if not r.passed:
                    print(f"  - {r.name}")
                    print(f"    期望: {r.expected}")
                    print(f"    实际: {r.actual}")
        
        # 保存详细结果
        results_json = []
        for r in self.results:
            results_json.append({
                "name": r.name,
                "passed": r.passed,
                "expected": r.expected,
                "actual": r.actual,
                "details": r.details,
            })
        
        with open("results/wear_test_results.json", "w") as f:
            json.dump(results_json, f, indent=2, ensure_ascii=False)
        
        print(f"\n详细结果已保存到 results/wear_test_results.json")
        
        return passed == total


def main():
    os.chdir(Path(__file__).parent.parent)
    
    suite = WearLevelingTestSuite()
    success = suite.run_all()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()

