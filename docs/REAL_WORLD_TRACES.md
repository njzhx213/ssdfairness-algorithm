# 使用真实 SSD Traces 测试

## Meta Baleen/Tectonic Traces

### 来源

[CMU PDL Baleen Dataset](https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/)

> "These traces are anonymized Meta production workloads from a flash cache (CacheLib) in front of a bulk storage system (Tectonic)."
> — USENIX FAST 2024

### 下载

```bash
# 推荐: 0.1% 采样 (15MB 压缩)
wget https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/storage_0.1.tar.gz
tar -xzf storage_0.1.tar.gz

# 或者: 1% 采样 (0.15GB 压缩)
wget https://ftp.pdl.cmu.edu/pub/datasets/Baleen24/storage.tar.gz
tar -xzf storage.tar.gz
```

### 转换格式

```bash
# 转换单个 region
python scripts/convert_baleen_trace.py \
    storage/Region1/full_0_0.1.trace \
    traces/baleen/region1.csv

# 带采样 (10% 的 0.1% = 0.01%)
python scripts/convert_baleen_trace.py \
    storage/Region1/full_0_0.1.trace \
    traces/baleen/region1_sample.csv \
    --sample 0.1 --max 50000
```

### 运行测试

```bash
# 使用 Baleen trace 测试损耗均衡
./build/Release/ssd-fairness.exe \
    --trace traces/baleen/region1.csv \
    --scheduler wear \
    --wear-blocks 256

# 对比测试
./build/Release/ssd-fairness.exe \
    --trace traces/baleen/region1.csv \
    --scheduler flin
```

### Trace 特点

| Region | 特点 |
|--------|------|
| Region1 | 通用工作负载 |
| Region2 | 读密集型 |
| Region3 | 写密集型 |
| ... | 不同数据中心 |

### 参考文献

1. **Baleen: ML Admission & Prefetching for Flash Caches**  
   Daniel Lin-Kit Wong et al., USENIX FAST 2024

2. **The CacheLib Caching Engine**  
   Benjamin Berg et al., USENIX OSDI 2020

3. **Facebook's Tectonic Filesystem**  
   Satadru Pan et al., USENIX FAST 2021

---

## 其他公开 SSD Traces

### SNIA IOTTA Repository

[http://iotta.snia.org/](http://iotta.snia.org/)

- Microsoft Enterprise Traces
- FIU Traces
- CloudPhysics Traces

### MSR Cambridge Traces

[https://github.com/microsoft/MSR-Cambridge-Traces](https://github.com/microsoft/MSR-Cambridge-Traces)

- 企业存储工作负载
- 多种应用类型

### 使用建议

1. **多样性**: 使用多个 regions 测试
2. **规模**: 从小样本开始，逐步增加
3. **对比**: 合成 traces vs 真实 traces
4. **指标**: 关注损耗分布和公平性

