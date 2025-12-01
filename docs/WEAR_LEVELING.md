# 损耗均衡调度器 (Wear-Aware Scheduler)

## 概述

本功能扩展了 SSD 公平性模拟器，添加了损耗均衡支持。调度器不仅考虑租户公平性，还考虑闪存块的物理损耗，以延长 SSD 使用寿命。

## 核心组件

### 1. WearMonitor 类 (`include/wear_monitor.hpp`)

跟踪每个物理块的擦除次数和实现损耗感知分配策略。

```cpp
class WearMonitor {
    // 配置
    WearConfig config_;
    
    // 每块统计
    std::vector<BlockStats> blocks_;  // 擦除次数, 有效/无效页等
    
    // 地址热度追踪
    std::unordered_map<uint64_t, AddressStats> address_stats_;
    
    // 核心功能
    void record_erase(uint32_t block_id, double timestamp);
    bool is_hot_address(uint64_t lba);
    std::optional<uint32_t> allocate_block(bool for_hot_data);
    double get_wear_bias(uint32_t block_id);
};
```

### 2. WearAwareScheduler 类 (`include/scheduler_impl.hpp`)

结合 FLIN 的公平性调度和损耗感知分配。

**调度策略:**
```
score = slowdown_factor × read_boost × wear_bias
```

- `slowdown_factor`: 基于 FLIN 的减速公平性
- `read_boost`: 保护读请求延迟
- `wear_bias`: 惩罚目标块损耗严重的写请求

### 3. 冷热数据分类

使用 EWMA 跟踪每个逻辑地址的写入频率：

```cpp
// 写入频率 > hot_threshold → 热数据
bool is_hot = ewma_frequency > hot_threshold;
```

**分配策略:**
- 热数据 → 分配到已损耗的块（集中损耗）
- 冷数据 → 分配到新块（均匀分布）

## 使用方法

```bash
./ssd-fairness --trace workload.csv --scheduler wear \
    --wear-blocks 1024 \
    --wear-pe-cycles 3000 \
    --wear-hot-threshold 10 \
    --wear-bias 0.5
```

### 参数说明

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `--wear-blocks` | 1024 | 物理块数量 |
| `--wear-pe-cycles` | 3000 | 最大擦除周期 (TLC ≈ 1000-3000) |
| `--wear-hot-threshold` | 10 | 热数据阈值 (写入/秒) |
| `--wear-bias` | 0.5 | 损耗偏置强度 (0.0-1.0) |

## 输出指标

```
=== Wear Leveling Statistics ===
Total erases: 77           # 总擦除次数
Min erase count: 0         # 最小块擦除次数
Max erase count: 31        # 最大块擦除次数
Avg erase count: 0.30      # 平均擦除次数
Erase stddev: 1.96         # 擦除次数标准差
Wear CV: 6.52              # 变异系数 (越低越好)
Est. remaining lifetime: 3.15  # 预估剩余寿命
================================
```

### 指标解读

| 指标 | 含义 | 目标 |
|------|------|------|
| **Wear CV** | 损耗分布均匀度 | 越低越好 |
| **Max erase** | 最损耗块的擦除次数 | 越低越好 |
| **Est. lifetime** | 预估剩余使用时间 | 越高越好 |

## 测试结果

使用生成的测试 traces 验证:

| 场景 | Max Erase | Wear CV | Est. Lifetime |
|------|-----------|---------|---------------|
| 热数据 | 77 | 15.97 | 1.32 |
| **冷数据** | **31** | **6.52** | **3.15** ✅ |
| 混合 | 50 | 15.97 | 0.81 |

**结论**: 冷数据场景下损耗分布更均匀，预估寿命提升 2.4 倍。

## 实现细节

### 块分配算法

```
热数据分配:
  选择擦除次数最高的可用块
  原因: 集中热数据在已损耗块，避免损耗扩散

冷数据分配:
  选择擦除次数最低的可用块
  原因: 分散冷数据到新块，均衡总体损耗
```

### GC 牺牲块选择

```
score = garbage_ratio × wear_factor

热数据: prefer 高损耗块 (will be erased anyway)
冷数据: prefer 低损耗块 (spread wear)
```

## 文件结构

```
include/
├── wear_monitor.hpp     # WearMonitor 和 WearConfig
├── scheduler_impl.hpp   # WearAwareScheduler (末尾)
├── simulator.hpp        # WearStats 结构体
└── types.hpp           # Request.lba, Request.block_id

src/
├── simulator.cpp        # 收集 wear stats
├── scheduler_factory.cpp # 注册 "wear" 调度器
├── main.cpp            # 命令行参数和输出
└── trace_reader.cpp    # 解析地址字段

scripts/
└── generate_wear_traces.py  # 生成测试 traces

traces/wear/
├── wear_hot_data.csv   # 热数据场景
├── wear_cold_data.csv  # 冷数据场景
├── wear_mixed.csv      # 混合场景
└── wear_skewed.csv     # 倾斜场景
```

## 指标和分析功能

### 损耗分布指标

损耗均衡功能在 `Metrics` 类和 CSV 输出中集成了以下指标：

| 指标 | 描述 | 计算方法 | 目标 |
|------|------|----------|------|
| `total_erases` | 总擦除次数 | Σ(block.erase_count) | - |
| `min_erase_count` | 最小块擦除次数 | min(block.erase_count) | 越高越好 |
| `max_erase_count` | 最大块擦除次数 | max(block.erase_count) | 越低越好 |
| `avg_erase_count` | 平均擦除次数 | total_erases / num_blocks | - |
| `erase_variance` | 擦除次数方差 | Σ(x-μ)²/n | **越低越好** |
| `erase_stddev` | 擦除次数标准差 | √variance | **越低越好** |
| `wear_cv` | 变异系数 | stddev / avg | **越低越好** |

### 寿命预测

SSD 寿命预测公式：

```
estimated_lifetime = (max_pe_cycles - max_erase_count) / erase_rate

其中:
- max_pe_cycles: 块的最大 P/E 周期 (TLC ≈ 1000-3000)
- max_erase_count: 当前最损耗块的擦除次数
- erase_rate: 擦除速率 = total_erases / simulation_time
```

### CSV 输出文件

运行 wear scheduler 会生成三种 CSV 文件：

1. **`{name}.csv`** - 传统的每用户性能指标
2. **`{name}_wear.csv`** - 损耗均衡专用指标
3. **`{name}_comprehensive.csv`** - 综合报告 (性能 + 损耗 + 每用户统计)

综合报告示例：
```csv
# SUMMARY METRICS
metric,value
simulation_time_s,0.0166072
fairness_combined,0.497123
fairness_throughput,0.407181
fairness_latency,0.587065

# WEAR LEVELING METRICS
metric,value
total_erases,2
min_erase_count,0
max_erase_count,2
avg_erase_count,0.0078125
erase_variance,0.015564
erase_stddev,0.124756
wear_cv,15.9687
estimated_lifetime_s,24.8941

# PER-USER STATISTICS
user_id,completed,avg_latency_s,avg_throughput_bytes_per_s,total_bytes
0,600,0.000537,7624080,2457600
...
```

### 工作负载生成

使用 `scripts/generate_traces.py` 生成具有不同热/冷分布的测试工作负载：

```bash
# 生成所有损耗均衡测试工作负载
python scripts/generate_traces.py --workloads wear_hot_data wear_cold_data wear_mixed wear_skewed
```

| 工作负载 | 描述 | 地址模式 |
|---------|------|---------|
| `wear_hot_data` | 热数据场景 - 80%写入集中在热点地址 | hotspot |
| `wear_cold_data` | 冷数据场景 - 写入均匀分布 | random |
| `wear_mixed` | 混合场景 - 冷热用户混合 | hotspot + random |
| `wear_skewed` | 倾斜场景 - 日志+备份+读+突发用户 | mixed |
| `wear_sequential` | 顺序访问 - 测试顺序写入模式 | sequential |
| `wear_random` | 随机访问 - 测试随机写入模式 | random |

## 未来改进

1. **动态热度阈值**: 根据整体写入率自适应
2. **垃圾回收模拟**: 更精细的 GC 触发和块迁移
3. **多级损耗分组**: 将块分成多个损耗等级
4. **磨损预测**: 基于历史模式预测未来损耗
5. **SLC/TLC 缓存**: 模拟混合模式 SSD

## 参考文献

1. "Understanding the Impact of Data Layout on SSD Endurance" - MSST 2014
2. "Improving Flash Storage System Endurance through Workload Isolation" - FAST 2020
3. "FLIN: Enabling Fairness and Enhancing Performance in Modern NVMe SSDs" - ISCA 2018

