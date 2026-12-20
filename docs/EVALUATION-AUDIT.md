# EVALUATION AUDIT —— 评估交接与 test 决策

本文用于避免把 dev-3000 的工程结果误写成完整 test 结果，也避免重复已经完成的实验。

## 已确认

- 现有 `docs/findings.md` 的数字来自 `dev-3000`，统一口径是 2,800 个自由选择决策点。
- 完整 test 定义为 `source == 'tenhou_to_mjai'`，共 501,724 局；当前仓库没有该划分的 raw 评估结果。
- 完整 test 的过滤后决策点数与总运行成本仍未测量。
- 现有 4B 的 `n_legal` 分层已经完成；0.6B 分层、是否副露与巡目分层仍是新增分析，不应重复 4B 已有表格。

## 首分片 held-out 结果

从 `tenhou-release-00000.parquet` 按固定哈希规则抽 300 局，每局取一个自由选择弃牌点。抽样对局与已提供的训练集、开发集无相同 ID。两种方法在相同位置预测真人弃牌。

| 方法 | 人类 top-1 |
|---|---:|
| Qwen3-0.6B 全池 LoRA，L0，prior=none | 213/300（71.0%） |
| 牌效基线 B0 | 150/300（50.0%） |

按局配对 bootstrap 4,000 次，差值为 21.0 个百分点，95% 区间为 15.0 至 26.7 个百分点。RTX 2080 Ti 上的 FP16 推理耗时 41 秒，不含模型加载。结果覆盖首个分片。逐点结果保存在私有集群目录中。

## 扩展评估的成本核查

1. 在有 parquet 的环境运行 `scripts/extract_decision_points.py --sources tenhou_to_mjai --no-write`。
2. 保存扫描局数、成功重放局数、自由决策点数、合法动作数分布与耗时。
3. 在相同环境对 100–1,000 个 test 决策点做 AnyJev 基准，记录模型、dtype、level、候选数与 wall time。
4. 按实测点数和候选数分布估算完整 test 的 GPU 时间；不要用 501,724 局直接乘一个未经验证的单局平均值。

成本估算可复现为：

```bash
python scripts/estimate_test_cost.py \
  --decision-points <count> \
  --seconds-per-point <measured_seconds> \
  --passes 1 \
  --overhead-minutes <measured_overhead> \
  --out data/processed/test-cost.json
```

## 第二阶段：选择评估口径

- 若完整 test 成本可接受：固定配置后跑完整 test，并保存 raw JSONL。
- 若不可接受：预先确定按合法动作数、巡目与副露状态分层的随机 test 子样本；报告每层样本数、覆盖率、置信区间与未运行完整 test 的限制。
- 默认抽样工具为 `scripts/sample_decision_points.py`；它使用固定 seed、按 `n_legal` 与 `has_meld` 比例分层，并写出 manifest：

```bash
python scripts/sample_decision_points.py \
  --input data/processed/test-decision-points.jsonl.gz \
  --output data/processed/test-sample.jsonl \
  --target <sample_size> \
  --seed evaluation-audit-v1 \
  --manifest data/processed/test-sample.manifest.json
```
- test 子样本只能用于最终估计，不能根据结果临时扩大或缩小样本并继续使用同一显著性结论。

## 不应重复或新增的工作

- 不重复 4B 的现有 `n_legal` 分层。
- 不把更多 dev seed 当作 test 证据。
- 不把与 Mortal 的一致率称为绝对麻将强度；人类标签与参照同源风险仍需保留。
- 不在 test 结果出来后再挑选最有利的指标、模型或样本。

## 交付物

- test 过滤计数与运行日志；
- 成本估算或完整 test raw 结果；
- 若抽样则有抽样规则、分层表与不确定性；
- 更新后的指标表与最终报告限制说明。

`scripts/metrics_table.py` 现在还会输出按对局聚类的 95% bootstrap 区间，以及各模型相对 B0 的人类 top-1 差值区间；默认 2,000 次重采样，可用 `--bootstrap-resamples` 与 `--seed` 固定口径。
