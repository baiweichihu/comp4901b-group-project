# COMP 4901B 小组项目

香港科技大学 COMP 4901B（Large Language Models, Fall 2026）课程项目，团队 3 人。

本仓库是团队协作空间：工作文档用中文，需要提交的产物用英文（放在 `submit/` 下）。

## 项目方向

以立直麻将的「何切」（该打哪张牌）决策作为探针，考察通用决策模型在领域专精任务上的表现。

当前工作方向：把结构化场况（**统一编码为结构化 JSON**）喂给开源小模型（Base = Qwen3-4B），用 AnyJev 从 next-token logits 读出候选弃牌的概率分布；以 **Mortal 等模型作为参照策略**，比较零样本与经 FT 之后，模型在候选牌上的分布对它的**贴合度**。训练标签取自牌谱中的**人类实际弃牌**。另有一条稳健性对照：当读取层对多个候选给出相近概率时，**缩小到高置信子集、让同一模型再决策一次**，看首选动作是否翻转（`docs/evaluation.md` D13）。

**当前阶段：** 数据管线、参照通路、训练与 **dev-3000 评估**已跑通，结论与现有数字见 **`docs/findings.md`**。完整 `tenhou_to_mjai` test 集尚未评估；先需要统计过滤后的决策点数并估算 AnyJev 成本。Proposal 已于 **2026-10-09 提交到课程平台**（`submit/proposal/proposal.tex` / `proposal.pdf`：2 页、7 个固定标题、14 条引用）。剩余工作包括最终报告、交接与 test 评估决策。**截止日期已统一为 2026-12-20**（所有部分同一个日期，旧的分阶段日期作废）。外部依赖（AnyJev、Mortal 权重、Tacit 权重、akochan 的可用性与许可）已基本核实，核实状态见 `docs/DESIGN.md` §8。

首个 `tenhou_to_mjai` 分片的 300 局对照结果见 [评估记录](docs/EVALUATION-AUDIT.md)。

**文档入口：** 总体概览与已决策 / 未决策索引见 `docs/DESIGN.md`；各项决策的依据与影响见 `docs/` 下的对应明细文档（见下方目录树）；当前阶段的逐条进度见 `TODO.md`。

## 目录结构

```
.
├── README.md                      # 本文件：项目说明与文档地图
├── AGENTS.md                      # agent 协作约定（仅本机，不入库）
├── .agent/                        # agent 内部空间（仅本机，不入库）
├── TODO.md                        # 任务清单：Proposal 阶段的逐条进度
├── docs/                          # 团队工作文档（中文）
│   ├── DESIGN.md                  # 总体设计（概览）：核心问题、方案骨架、已决策 / 未决策索引
│   ├── ROADMAP.md                 # 步骤总表：从 Proposal 到最终报告的实施阶段（讨论分工用）
│   ├── decision-scope.md          # 明细：决策范围与合法动作集
│   ├── data.md                    # 明细：数据来源、划分、参照权重训练数据剔除
│   ├── data-format.md             # 明细：数据集的事件结构与字段字典（实测）
│   ├── labels.md                  # 明细：训练标签与监督来源
│   ├── model-and-training.md      # 明细：Base 模型与训练方式
│   ├── evaluation.md              # 明细：评测标准、指标与分层
│   └── Proposal-Requirements.md   # 课程 PDF 中与 Proposal 相关的要求摘录
├── scripts/                       # 数据侧脚本：下载配方、parquet → JSONL、事件扫描
├── knowledge/                     # 外部知识库（仅本机，不入库）
├── data/                          # 下载的原始数据与派生产物（仅本机，不入库）
├── refs/                          # 课程原始材料（只读）
│   └── COMP4901B_Course_Project_Overview.pdf
└── submit/                        # 需要提交的英文产物
    └── proposal/                  # proposal.tex（交付源）+ proposal.pdf（2 页定稿）
```

`AGENTS.md`、`.agent/`、`knowledge/` 与 `data/` 已加入 `.git/info/exclude`，仅本机可见，不会进入远程仓库。

## 文档约定

- 工作文档用中文，需要提交的产物用英文。
- 提交侧的事实以课程文件为准，即 `refs/COMP4901B_Course_Project_Overview.pdf`。
- `docs/DESIGN.md` 是**概览**（骨架、索引、外部事实）；各项决策的依据与影响以对应的明细文档为准。**概览与明细冲突时，以明细文档为准。**
- 每份明细文档开头有「**快速检查**」一节：只列已决策与未决策的条目（一条一句），不写原因。
- 明细文档的正文**只写已决策项**（每条给出依据与影响）；未决策项一律集中在一节，按**阻塞原因**归类（卡在实测 / 卡在上游项 / 卡在规模与算力），不得当作已定。
- 已决策项编号用 `D`，未决策项编号用 `U`，便于跨文档引用（如 `docs/data.md` U1）。
- 提交产物的**交付源是 `submit/proposal/proposal.tex`**；`proposal.pdf` 由它编译得到，改内容时先改 tex。
