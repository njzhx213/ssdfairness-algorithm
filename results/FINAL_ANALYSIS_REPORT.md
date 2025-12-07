# SSD 公平性模拟器 - 最终 Trace 分析报告

**生成时间**: 2025-11-30

---

## 📊 测试 Trace 概述

| Trace | 来源 | 类型 | 用户数 | 请求数 | 特点 |
|-------|------|------|--------|--------|------|
| **Baleen Region1** | Meta 生产环境 | 读密集 (~80% READ) | 74 | 143,618 | 真实生产负载 |
| **SSDTrace Sample** | YCSB RocksDB | 读密集 (100% READ) | 17 | 1,695 | 基准测试负载 |
| **Comprehensive** | 综合测试 | 混合读写 | 932 | 20,000 | 多模式测试 |

---

## 📈 读密集 Trace 分析 (Baleen Region1)

### 各调度器性能对比

| 调度器 | 完成请求 | 平均延迟 | 延迟公平性 | 吞吐量公平性 |
|--------|----------|----------|------------|--------------|
| **RR** | 143,618 | 16.0ms | 0.241 | 0.0286 |
| **FLIN** | 143,618 | 16.0ms | 0.241 | 0.0286 |
| **DRR** | 143,618 | - | - | - |
| **QFQ** | 143,618 | - | - | - |

### 用户延迟分布 (Top 10)

| User ID | 完成请求 | 平均延迟 | 吞吐量 (MB/s) | 总字节 |
|---------|----------|----------|---------------|--------|
| 0 | 50,018 | 13.5ms | 192.7 | 130.2 GB |
| 1 | 30,971 | 7.0ms | 248.7 | 53.6 GB |
| 2 | 17,890 | 22.6ms | 223.3 | 90.4 GB |
| 3 | 11,724 | 4.4ms | 255.3 | 13.2 GB |
| 4 | 1,996 | 26.1ms | 261.5 | 13.6 GB |
| 5 | 3,506 | 28.2ms | 261.4 | 25.9 GB |
| 6 | 1,861 | 23.2ms | 261.7 | 11.3 GB |
| 7 | 5,550 | 24.7ms | 256.0 | 35.1 GB |
| 8 | 177 | 30.5ms | 262.1 | 1.4 GB |
| 9 | 933 | 26.9ms | 261.9 | 6.6 GB |

---

## 📈 写密集 Trace 分析 (SSDTrace Sample)

### 各调度器性能对比

| 调度器 | 完成请求 | 平均延迟 | 用户数 |
|--------|----------|----------|--------|
| **RR** | 1,695 | 0.64ms | 17 |
| **FLIN** | 1,695 | 0.64ms | 17 |
| **DRR** | 1,695 | 0.64ms | 17 |
| **QFQ** | 1,695 | 0.64ms | 17 |

### 用户延迟分布

| User ID | 完成请求 | 平均延迟 | 吞吐量 (MB/s) |
|---------|----------|----------|---------------|
| 0 | 29 | 0.44ms | 260.0 |
| 1 | 120 | 0.65ms | 178.3 |
| 2 | 120 | 0.63ms | 180.8 |
| 3 | 115 | 0.68ms | 184.3 |
| 4 | 108 | 0.66ms | 173.9 |
| 5 | 116 | 0.66ms | 180.8 |
| ... | ... | ... | ... |

---

## 🔧 损耗均衡分析 (Wear-Aware Scheduler)

### 综合测试结果

| 指标 | 值 | 说明 |
|------|-----|------|
| **总擦除次数** | 0-156 | 取决于写入量 |
| **最小擦除计数** | 0-4 | 磨损最轻的块 |
| **最大擦除计数** | 0-6 | 磨损最重的块 |
| **平均擦除计数** | 0-4.875 | 所有块平均 |
| **擦除标准差** | 0-0.56 | 磨损分布 |
| **Wear CV** | 0-0.115 | 变异系数 (越低越好) |
| **块数量** | 32-64 | 配置参数 |
| **芯片数量** | 4 | 并行通道 |
| **迁移次数** | 9 | 负载均衡迁移 |
| **芯片负载方差** | 2.39e+06 | 芯片间负载分布 |

### Wear CV 解读

| CV 范围 | 评级 | 说明 |
|---------|------|------|
| 0.00 - 0.10 | ⭐⭐⭐⭐⭐ 优秀 | 近乎完美的磨损均衡 |
| 0.10 - 0.20 | ⭐⭐⭐⭐ 良好 | 良好的磨损分布 |
| 0.20 - 0.30 | ⭐⭐⭐ 一般 | 可接受的均衡性 |
| > 0.30 | ⭐⭐ 较差 | 需要改进 |

**当前结果**: CV = 0.115 → **⭐⭐⭐⭐ 良好**

---

## 📋 完整指标清单

### 1. 公平性指标

| 指标 | 计算方法 | 用途 |
|------|----------|------|
| **Request Fairness** | Jain's Index on 请求数 | 请求分配公平性 |
| **Byte Fairness** | Jain's Index on 字节数 | 带宽分配公平性 |
| **Latency Fairness** | Jain's Index on 1/延迟 | 延迟公平性 |
| **Slowdown Fairness** | min(slowdown)/max(slowdown) | FLIN 减速公平性 |
| **Throughput Fairness** | Jain's Index on 吞吐量 | 吞吐量公平性 |

### 2. 性能指标

| 指标 | 单位 | 说明 |
|------|------|------|
| **Completed Requests** | 个 | 完成的请求总数 |
| **Avg Latency** | 秒 | 平均请求延迟 |
| **Throughput** | bytes/s | 平均吞吐量 |
| **Simulation Time** | 秒 | 模拟总时间 |

### 3. 损耗均衡指标

| 指标 | 单位 | 说明 |
|------|------|------|
| **Total Erases** | 次 | 总块擦除次数 |
| **Min/Max/Avg Erase** | 次 | 擦除计数分布 |
| **Erase Variance** | - | 擦除计数方差 |
| **Erase Stddev** | - | 擦除计数标准差 |
| **Wear CV** | - | 变异系数 (stddev/mean) |
| **Erase Rate** | 次/秒 | 擦除速率 |
| **Estimated Lifetime** | 秒 | 预估剩余寿命 |
| **Hot-Flip Detected** | 次 | 热翻转攻击检测 |
| **Migrations** | 次 | 数据迁移次数 |
| **Chip Load Variance** | - | 芯片负载方差 |

---

## 🎯 调度器推荐

### 场景匹配表

| 场景 | 推荐调度器 | 原因 |
|------|------------|------|
| 均匀负载 | RR | 简单高效 |
| 大小差异大 | DRR | 字节级公平 |
| 延迟敏感 | FLIN | 减速公平性 |
| 加权优先级 | QFQ | 支持权重 |
| 长期运行 | Wear-Aware | 延长 SSD 寿命 |

---

## 📁 结果文件位置

```
results/
├── baleen_region1_rr.csv        # Baleen RR 结果
├── baleen_region1_flin.csv      # Baleen FLIN 结果
├── baleen_region1_drr.csv       # Baleen DRR 结果
├── baleen_region1_qfq.csv       # Baleen QFQ 结果
├── ssdtrace_sample_rr.csv       # SSDTrace RR 结果
├── ssdtrace_sample_flin.csv     # SSDTrace FLIN 结果
├── ssdtrace_sample_drr.csv      # SSDTrace DRR 结果
├── ssdtrace_sample_qfq.csv      # SSDTrace QFQ 结果
├── results_wear.csv             # 损耗均衡指标
├── results_comprehensive.csv    # 综合测试结果
└── FINAL_ANALYSIS_REPORT.md     # 本报告
```

---

## ✅ 损耗均衡实现状态

| 要求 | 状态 | 实现 |
|------|------|------|
| 块磨损计数器 | ✅ | `WearMonitor::blocks_[].erase_count` |
| 冷热数据分类 | ✅ | `is_hot_address()` + EWMA |
| 逻辑到物理映射 | ✅ | `Request::lba`, `Request::block_id` |
| 磨损感知块分配 | ✅ | `allocate_hot_block()`, `allocate_cold_block()` |
| 垃圾回收 | ✅ | `select_gc_victim()` |
| 芯片并行性 | ✅ | `num_chips`, `chip_id`, `suggest_migration()` |
| 配置钩子 | ✅ | `--wear-blocks`, `--wear-pe-cycles`, etc. |
| 方差/标准差报告 | ✅ | `get_wear_variance()`, `get_wear_stddev()` |
| 寿命预测 | ✅ | `estimate_remaining_lifetime()` |
| Hot-flip 检测 | ✅ | `hot_flip_detected` |
| Trace 生成器 | ✅ | `generate_comprehensive_traces.py` |

---

## 📚 参考资料

1. [FLIN Paper](https://www.usenix.org/conference/fast18/presentation/shin) - Fairness-aware Latency Interference Normalizer
2. [Baleen Traces](https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/) - Meta Production Flash Cache Traces
3. [SNIA IOTTA](https://iotta.snia.org/traces/block-io) - Block I/O Trace Repository
4. [YCSB](https://github.com/brianfrankcooper/YCSB) - Yahoo! Cloud Serving Benchmark

