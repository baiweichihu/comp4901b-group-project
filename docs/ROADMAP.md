# ROADMAP —— 从 Proposal 到最终报告的实施步骤

**最后更新：** 2026-12-07  
**本文用途：** 讨论分工用的**步骤总表**。只列"要做什么、产出什么、依赖什么、卡在哪"，**不写决策依据**（依据见各明细文档），**也不指派负责人**。  
**上位文档：** `DESIGN.md`；当前阶段的逐条待办见 `TODO.md`。

---

## 快速检查

**本文件怎么用**

- §1 是七个大块的总览表，用于切分工边界；
- §2 逐块给出目标 / 要做的事 / 产出物 / 出口判据；块内的 bullet 是细步骤，可按 bullet 再切小工；
- §3 是横切事项；
- "卡在哪"一列指向具体的未决策项或未做实测；**有卡点不等于该块不能开工**。

**进度（2026-12-07）**

- **截止日期：** 全部合并为 **2026-12-20**，旧的分阶段日期（含 10-29 里程碑）作废。
- **A（Proposal）已定稿、已编译、已提交**（`submit/proposal/proposal.tex` / `proposal.pdf`：2 页、7 个固定标题、14 条引用；2026-10-09 交到课程平台）；
- **B–E 与 dev-3000 评估已完成**：脚本在 `scripts/`，现有数字与判定见 `docs/findings.md`，工作分支 `data-pipeline`（PR #1）；
- **首分片抽样评估已完成**：`tenhou_to_mjai` 首个分片抽取 300 局，每局一个决策点；结果见 [评估记录](EVALUATION-AUDIT.md)。完整 test 的覆盖率与成本仍未测量；
- **G（报告与交付）进行中**：最终报告、test 评估决策与向 Haoyang / Ka Wang 的交接仍待完成；
- 下面总览表的「卡在哪」一列是 2026-11-25 的状态，**多数已解除**（B、C、D、E、F 各块均已跑通），保留原文仅作历史参考。

---

## 1. 大块总览

| 块 | 内容 | 产出物 | 前置 | 卡在哪 | 相关文档 |
|---|---|---|---|---|---|
| **A** | Proposal | 1–2 页英文 proposal | — | 无（已提交） | `Proposal-Requirements.md` §1–§3、§5 |
| **B** | 环境与依赖准备 | 环境脚本 + 版本记录 | 可与 C 并行 | 本机无 GPU；目标环境未实测 | `model-and-training.md` D5、§3 |
| **C** | 数据预处理 | 决策点数据集 + 序列化器 + 复现配方 | B（序列化结果要能被 tokenizer 接受） | dev 的规模与切法未定 | `data.md`、`decision-scope.md`、`data-format.md` |
| **D** | 推理与参照通路 | 单点推理接口 + 开销实测 + 参照排序与分布 | C | `L0` 开销未实测；mjai 消费方式待验证 | `evaluation.md` D12、D3、D6、D8、D13、U3 |
| **E** | 模型训练 | 基线数字 + 微调权重 + 训练日志 | D | LoRA 超参；精度策略 | `model-and-training.md` D3、D4、D8、U2、U6 |
| **F** | 模型评估 | raw 结果 + 指标表 | E | k / p 取值；test 规模 | `evaluation.md` D7、D11、D13、U1、U2 |
| **G** | 报告与交付 | 最终报告 + 复现说明 | F | — | `Proposal-Requirements.md` §5 |

---

## 2. 各大块明细

### A. Proposal

**目标：** 把已定方案写成课程要求的 1–2 页英文 proposal。

**状态（2026-10-09）：已完成。** `submit/proposal/proposal.tex` / `proposal.pdf` 按 7 个固定标题成稿（2 页、14 条引用），完成两轮自检，并**已提交到课程平台**。

**要做的事**（留档，供最终报告复用写作素材）

- 按 `Proposal-Requirements.md` §3 的 7 个固定标题组织内容；
- `Work plan` 一节需要"who owns each part"（已定，见 `submit/proposal/proposal.tex` §7）；
- `Related work` 的素材取自 `knowledge/`（本机目录）与 `evaluation.md` §4.1；
- `Resources and risks` 需给算力的量级说法（已在 §6 给出）；
- 写完对照 Minimum technical expectations 自检（`Proposal-Requirements.md` §5）。

**产出物：** `submit/` 下的英文 proposal（交付源为 `proposal.tex`）。

**出口判据：** 提交完成。✅

**卡在哪：** 无。

---

### B. 环境与依赖准备

**目标：** 在算力环境上得到一套跑得通的依赖组合。

**要做的事**

- 在目标环境（优先院校集群，次选 Colab）上安装 AnyJev，拉取 Qwen3-4B 与备选 Qwen3.5-0.8B；
- 拉取第三方 Mortal 权重（`mortal.onnx` / `grp.onnx` / `tenpai.onnx`），确认能推理；
- 确认是否需要 `libriichi`（它同时是 HF 数据集的加载 / 校验工具，AGPL-3.0-or-later）；
- 记录版本、安装步骤与踩坑。

**产出物：** 环境脚本 + 版本记录。

**出口判据：** 能跑通一个最小例子（读入一个状态，得到候选动作的分数）。

**卡在哪：** 本机无 GPU（`model-and-training.md` D5）；目标环境的可用性未实测（同文件 §3）。

---

### C. 数据预处理

**目标：** 把原始牌谱变成可直接喂模型的决策点样本。

**要做的事**

- **获取与划分：** 下载 24 个 shards；按 `source` 列切分 train / test（test = `tenhou_to_mjai` 501,724 局，train = 其余三个 source 1,619,230 局）；**从 train 中再切一小块作 dev**（规模与切法未定，`data.md` U6 / D8）；记录所用 shard 的 SHA-256；
- **决策点抽取：** 按 `decision-scope.md` D1–D9 取切牌时刻（含副露后与岭上），过滤"合法动作数 > 1"（按牌种去重计数），记录巡目 / 家是否副露过 / 是否岭上三项情境标签与**合法动作数**（分层要用），并统计决策点总数；
- **状态序列化：** 按 `decision-scope.md` D10 统一**结构化 JSON**编码；字段集**暂不挑选**（同文件 U7）；定派生数据的容器形式与是否缓存（`data.md` U4）。

**产出物：** 决策点数据集 + 序列化器 + 复现配方。

**出口判据：** 能按脚本从零重建 train / dev / test 且局数与文档相符；决策点总数统计出来且抽样核对无误；同一决策点可稳定复现同一序列化结果。

**卡在哪：** dev 的规模与切法（`data.md` U6）；字段集（`decision-scope.md` U7，已定"暂不挑选"）；派生数据形式（`data.md` U4）；决策点总数未统计。

---

### D. 推理与参照通路

**目标：** 打通"状态 → 候选分布"与"状态 → 参照输出"两条通路。

**要做的事**

- **读取层（AnyJev）：** 把候选牌（≤ 14 种）构造成选项集，落在 26 项上限内；接入 `raw` 与 `L0` 两种模式；实测 `L0` 的开销与"同一 state 挂多个问题"是否共享一次 prefill；注意 vLLM 后端只读 top-20 logprobs，超出的标签记 0；
- **候选集重评（`evaluation.md` D13）：** 读取层要支持"给定子集重问一次"——高置信子集缩小选项集后用同一模型再决策，产出偏好翻转所需的两次结果；
- **参照输出：** 用 Mortal v3 onnx 批量推理，得到动作排序与 `π_τ`；akochan 只做 top-1 / top-k 的抽样交叉验证；解决"从牌谱开头把事件喂到当前决策点"的实现问题（`evaluation.md` U3）。

**产出物：** 单点推理接口 + 开销实测记录 + 参照排序与分布。

**出口判据：** 给定一个决策点，各通路都能稳定产出结果（含子集重评的第二次决策），并给出单点耗时的实测值。

**卡在哪：** `L0` 开销未实测；mjai 事件的消费方式待实现验证（`evaluation.md` U3）。

---

### E. 模型训练

**目标：** 拿到基线刻度，并训出微调模型。

**要做的事**

- **基线臂：** 随机弃牌与牌效启发式；Base 零样本 `L0`（`DESIGN.md` §7 B0、B1）；
- **训练：** 自己写训练循环（`transformers` + `peft`），不用现成训练框架；采用 LoRA；训两个模型作对照（聚类 / 不聚类）；做打分头诊断臂。

**产出物：** 基线数字 + 微调权重 + 训练日志（含配置与 seed）。

**出口判据：** 零样本臂保留；模型文件全部保存（`evaluation.md` D11）；训练过程可复现。

**卡在哪：** LoRA 超参数（`model-and-training.md` U2）、精度策略（同文件 U6）；基线臂的规模取决于 D 的实测口径。

---

### F. 模型评估

**目标：** 在 test 划分上算出指标表，或以可复核的成本与统计依据说明采用 test 子样本。

**要做的事**

- 主指标 top-1 一致率；其余 top-k、top-p、MRR、JSD（`evaluation.md` D7）；
- **候选集重评的两项产出（同文件 D13）：** `preference-flip rate` 与按**合法动作数**分层的主指标；
- 定 top-k 的 k 与 top-p 的 p 取值（同文件 U1），定 test 规模（同文件 U2）；
- 按同文件 D8 计算标尺线四格的对照（含"牌效启发式 vs Mortal"，它同时是提案里的成功门槛）；
- 结果保留一份 raw，报告基于 raw 整理（同文件 D11）。

**产出物：** raw 结果 + 指标表。

**出口判据：** 报告里出现的每个数字都能从 raw 派生出来；若不跑完整 test，须记录决策点计数、抽样规则、运行成本与不确定性。

**卡在哪：** 完整 test 的决策点规模与 AnyJev 推理成本仍未量化；dev-3000 的现有结果不能替代 test 结果。

---

### G. 报告与交付

**目标：** 交付最终报告。

**要做的事**

- 写英文报告；
- 补齐成本与算力声明、failure analysis、limitations、responsible-use 讨论（`Proposal-Requirements.md` §5）；
- 保存 prompts、配置、模型与 API 版本、seed、评测代码（同处）；
- 整理复现配方（脚本 + 校验值，不含数据）。

**产出物：** 最终报告 + 代码与复现说明。

**出口判据：** 另一支队伍能据此复现。

**卡在哪：** 无。

---

## 3. 横切事项

### 3.1 合规

- 牌谱与任何派生数据不公开、不进 git（根 `.gitignore` 已覆盖 `/data/`）；公开物中的示例需用人工合成的假手牌（`data.md` D3）。
- Mortal 用的是第三方权重（模型卡未单独授予许可），报告中需记录来源、版本与 SHA-256，并如实声明它不是官方发布版（`DESIGN.md` §9）。
- 使用 akochan 的输出时需注明"使用了 akochan"（`evaluation.md` §5）。
- 项目不从天凤下载牌谱（`DESIGN.md` §9）。

### 3.2 环境

- Windows + PowerShell；本机无 GPU，算力优先院校集群、次选 Colab（`model-and-training.md` D5）。
- 工作文档用中文，提交产物用英文（`README.md`）。

### 3.3 算力与预算

- 备选方案 Colab 免费版：单次会话上限 12 小时，资源不保证，限额不公布（`model-and-training.md` §3）。院校集群的可用性尚未核实。
- 零样本臂用 `L0`，其单点推理成本是选项数的 K 倍，估算需按此计（`evaluation.md` D12）；候选集重评每条决策点再多一次前向（同文件 D13）。
- **量级已给出**（2026-10-09，`submit/proposal/proposal.pdf` §6）：1000 局抽样 509 打牌/局 → 语料约 1.1×10⁹ 个打牌事件（粗上界），故全量零样本读出不可行。精确的决策点总数与单点开销仍待实测，它决定 F 的 test 规模与 E 的训练规模。

### 3.4 组内分工

- 本文件不指派负责人，只提供可切分的工作单元与依赖关系。
- **分工已定**（2026-10-09，`submit/proposal/proposal.tex` §7）：数据准备与推理/参照通路 = Linfeng Li；模型训练 = Haoyang Pan；评测 = Ka Wang Mui；proposal、环境与报告 = 三人共同。

---

## 4. 来源

- `docs/DESIGN.md`（总体设计与实验阶梯）
- `docs/decision-scope.md`、`docs/data.md`、`docs/data-format.md`、`docs/labels.md`、`docs/model-and-training.md`、`docs/evaluation.md`
- `docs/Proposal-Requirements.md`（课程 PDF 摘录）
- `TODO.md`（Proposal 阶段任务清单）
- `submit/proposal/proposal.tex`（Proposal 定稿，已提交）
