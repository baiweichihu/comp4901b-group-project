# DESIGN —— 小模型 + AnyJev 走 AI 麻将路线

**最后更新：** 2026-10-09  
**状态：** 概览稿，尚未写实现代码；Proposal 已定稿并编译（`submit/proposal/proposal.tex` / `proposal.pdf`，2 页、14 条引用），**尚未交到课程平台**  
**规则：** 本文只给骨架、索引与外部事实。**各项细节以明细文档为准**（见 `README.md` 目录树）；正文若与明细文档冲突，以明细文档为准。

---

## 快速检查

**已决策**（每条只在明细文档里展开）

| 主题 | 已定 | 出处 |
|---|---|---|
| 决策范围 | 研究对象 = 打牌（何切）；决策点 = 一次切牌之前的时刻；合法动作集 = 手牌中出现的牌种（手切与摸切不区分）；副露后与岭上纳入；**放弃立直宣言**；非打牌决策不建模 | `decision-scope.md` D1–D9 |
| 数据 | 来源 = HF `hhim8826/tenhou-houou-mjai`；test 采用**方案 A**（= `source == 'tenhou_to_mjai'`，501,724 局），据此排除 Mortal 参照权重的训练窗口（宁多弃不少弃）；牌谱与派生数据不公开、不进 git；**不做玩家强度过滤**（数据集无强度字段） | `data.md` D1–D6 |
| 划分 | **dev = 从 train 中切一小块**（规模与切法暂不明确）；train 含 `tenhou_new` 的 2026 段（晚于 test 全部时段）**接受**，写进 limitations | `data.md` D7、D8 |
| 编码与字段 | 状态序列化**统一使用结构化 JSON**；字段集**暂不挑选**（实现时再定）；**不做多套编码的对照臂** | `decision-scope.md` U7 |
| 标签 | 训练标签 = **人类弃牌**；**Mortal 不参与训练**；损失只在打牌决策点上计算；**不做玩家强度过滤**；**不做标签去噪** | `labels.md` D1–D5 |
| 模型与训练 | Base = **Qwen3-4B**；备选 Qwen3.5-0.8B；SFT **暂定 LoRA**；**不做 FFT**；做打分头诊断臂；训练循环自己写 | `model-and-training.md` D1–D9 |
| 评测 | 主标准 = Mortal（参照策略）；口径 = 对 Mortal 决策的贴合度；指标 = top-1（主）/ top-k / top-p / MRR / JSD（+ preference-flip rate 与按合法动作数分层，见候选集重评）；akochan 只贡献 top-1 与 top-k；**不做 arena 类强度评测** | `evaluation.md` D1–D13 |
| 对照轴 | 适配（零样本 vs LoRA）、训练权重（per-decision vs per-game）、诊断（打分头）、**候选集重评（full-set vs 高置信子集重决策）** | `evaluation.md` D10、D13、`model-and-training.md` D4、D8 |
| 实验阶梯 | B0–B8 各层的现状与归属 | 本文 §7.1 |

**未决策**（完整索引；细节见各明细文档的"未决策"一节）

**本轮新事实与已结案项（2026-10-08 实测，详见 `data-format.md`）：** 数据集**没有逐局日期**、**没有玩家强度字段**（`start_game` 只有 `type` / `kyoku_first` / `aka_flag`）；体积 = 6,751,867,634 字节（6.75 GB = 6.29 GiB，卡片两处数字同源）。由此 `data.md` U1 选定**方案 A**（记为 D6）、U3 随之结案；`data.md` 的强度过滤项与 `labels.md` U2（强度过滤）、`labels.md` U4（去噪）**结案**；`TODO.md` #14、#20 **结案**。

**2026-10-09 追加结案：** ①`data.md` U2（train 侧时间边界）——接受 train 含 2026 段，写进 limitations（记为 D7）；②`data.md` U6（dev 划分）——**从 train 切一小块**，规模与切法暂不明确（记为 D8）；③状态序列化编码定为**结构化 JSON**、字段集暂不挑选、不做多套编码对照（`TODO.md` #25）；④算力口径为 **Colab 为主**（同 `model-and-training.md` D5）；⑤Proposal 定稿（7 个固定标题、2 页），算力量级为其新增内容；⑥Proposal 与另一稿合并后定稿：保留 JSD 与打分头诊断臂、恢复 Evaluation practice 段、**新增"候选集重评"对照轴**（记为 `evaluation.md` **D13**）、引用按首现顺序重排为 14 条。

**2026-11-25 追加：** ①算力口径改为**优先院校集群、次选 Colab**（`model-and-training.md` D5）；②**截止日期统一为 2026-12-20**，旧的分阶段日期（含 10-29 里程碑）作废；③`submit/proposal/` 已提交，不回改。

| 事项 | 卡在哪 | 出处 |
|---|---|---|
| dev 划分的规模与切法 | **待定**（已定"要切"） | `data.md` U6 |
| 派生的中间数据形式 | 上游项未定 | `data.md` U4 |
| train 是否全量使用 | 决策点总数与算力未估 | `data.md` U5 |
| 是否保留「Mortal 标签」对照臂、是否用软标签 | 待定 | `labels.md` U1、U5 |
| LoRA 超参数、精度策略（是否 QLoRA） | 训练时才定 | `model-and-training.md` U2、U6 |
| top-k 的 k、top-p 的 p 取值 | 尚未看过概率分布形态 | `evaluation.md` U1 |
| test 规模 | 算力未估 | `evaluation.md` U2 |
| 参照输出的获取方式（含 v4.1 能否批量） | 字段已实测，消费方式待实现验证 | `evaluation.md` U3 |
| 状态 schema 的字段集 | **暂不挑选**（编码已定为结构化 JSON） | `decision-scope.md` U7 |
| 算力预算 | 量级已给出（`submit/proposal/proposal.tex` §6：~10⁹ 打牌事件、`L0` 每决策 K 次 prefill）；精确数仍影响 test 规模与 train 是否全量 | `ROADMAP.md` §3.3 |

---

## 1. 核心问题

**「小模型 + AnyJev」这条路，适不适合走 AI 麻将（何切）？**

拆成三个可回答的子问题：

1. 一个通用小模型，在把决策问题正确喂给它之后，**能不能打**？（零样本能到什么水平）
2. 用牌谱监督训练之后，**能提升多少**？提升的上限在哪？
3. 在有限算力（单卡级）下，这条路线**值不值得继续投入**？另外，**候选集组成变化时决策稳不稳**？

**可检验的形式：** 在只改适配方式（零样本 → LoRA）的条件下，模型在候选牌上的 next-token 分布向**参照策略（Mortal）**靠拢了多少；成功门槛 = top-1 一致率同时超过 chance 与牌效启发式，且 FT 后有进一步提升（`evaluation.md` D8）。  
这与"像不像人类"不是同一个问题：人类弃牌在本项目中只是**训练标签**，评测标准是 Mortal（`labels.md` D1、`evaluation.md` D1）。

---

## 2. 方案骨架

```
场况 X  ──►  小模型 + AnyJev（读取层）  ──►  候选弃牌的概率分布  ──►  弃牌决策
                    ▲                                    │
                    │  LoRA（train 牌谱的人类弃牌）        └─►  高置信子集缩小选项集 → 同一模型再决策一次（D13）
```

| 组件 | 设定 |
|---|---|
| **X** | 结构化场况（自摸牌、手牌、牌河、副露、宝牌、点数、巡目、场况等；**编码统一为结构化 JSON**，字段集暂不挑选，见 `decision-scope.md` U7） |
| **y** | **人类弃牌**（train 标签，见 `labels.md` D1） |
| **Base** | **Qwen3-4B** + **AnyJev 作为读取层**：把候选牌当选项，从 next-token logits 读出概率分布 |
| **训练** | 在 train 牌谱上做 SFT，**暂定 LoRA**；不做 FFT（`model-and-training.md` D3、D6） |
| **评测** | 在 test 划分上，以 **Mortal 为参照策略**算贴合度；akochan 只贡献 top-1 与 top-k（`evaluation.md` D1、D6）；另做候选集重评（D13） |

### 2.1 工作假设

- 用的是**高段位、高质量牌谱**，默认这些对局接近理想，因此可以作为监督来源。
- **Mortal 的角色是参照策略。** 由此推出两件事：
  1. 标签取**人类弃牌**，Mortal 不进训练（`labels.md` D1）；
  2. 结论只写「**对 Mortal 决策的贴合度**」（`evaluation.md` D1）。
- Mortal 作为参照**有多强**，由标尺线（`evaluation.md` D8）量化——不需要 Mortal 的绝对强度数字。

---

## 3. 数据（细节见 `data.md`）

**来源（D1）：** HF `hhim8826/tenhou-houou-mjai`——天凤凤凰卓牌谱，Parquet，`events` 为 mjai 事件流；**2,120,954 局**（= 去重后 1,619,230 + `tenhou_to_mjai` 501,724），2015-01-01 – 2026-09-10 连续；四人、全带赤牌；已删 `names`、原 log id 换成内容哈希。

**剔除（D2）：** test 划分排除 Mortal 参照权重（v3）训练数据的时间窗，**宁多弃不少弃**。**已确认数据集没有逐局日期**（2026-10-08 实测），故采用**方案 A**：test = `source == 'tenhou_to_mjai'`（501,724 局），train = 其余三个 source。代价是 test 中约 **1.46%（约 7,000 局）**落在参照权重的训练窗口内（2023-03-11 – 03-25 那 15 天无法剔除），须写进 limitations。见 `data.md` D6、§3。

**划分（D6–D8）：** test = 方案 A（501,724 局，2023-03-11 – 2025-12-31）；train = 其余三个 source（1,619,230 局），并**从 train 中切一小块作 dev**（规模与切法暂不明确）。train 含 `tenhou_new` 的 **2026-01-01 – 2026-09-10** 一段，**晚于 test 的全部时段**；因无逐局日期无法只取一段，已决定**接受**并写进 limitations（`data.md` D7、D8）。

**发布（D3、D4）：** 牌谱与派生数据**不公开**、**不进 git**；仓库只保留"复现配方"（下载脚本、过滤条件、摘要校验值），数据放私有网盘。根目录 `.gitignore` 已覆盖 `/data/`（2026-10-09 落实）。

---

## 4. 训练标签（细节见 `labels.md`）

**人类弃牌（D1）：** 直接取牌谱中玩家的实际弃牌；**Mortal 不参与训练**。损失只在打牌决策点上计算（D3）。

**未决策：** 是否额外加"Mortal 标签"对照臂（U1）、标签是否去噪（U4）、是否用软标签 / 分布目标（U5）。

---

## 5. 训练（细节见 `model-and-training.md`）

| 项 | 设定 |
|---|---|
| Base（D1） | **Qwen3-4B** |
| 备选（D2） | Qwen3.5-0.8B，用于跑通 pipeline 与零样本下界臂，**不承载主结论** |
| 方式（D3、D6） | SFT **暂定 LoRA**；**不做 FFT** |
| 训练侧因子（D4） | 「聚类 / 不聚类」——两个模型作对照（方案 A：样本加权） |
| 诊断臂（D8） | 做「打分头」（冻结 Base，只训一个小排序头） |
| 算力（D5） | **优先院校集群，次选 Colab**（免费版）；队员本机跑不了本项目的训练与推理 |
| 实现（D9、D7） | 训练循环自己写，不用现成框架；不自行处理序列长度 |

**为什么必须本地跑开源权重：** 评测要读 next-token logprobs，闭源 API 不适用。

**未决策：** LoRA 超参数（U2）、精度策略 / 是否 QLoRA（U6）。

---

## 6. 评测（细节见 `evaluation.md`）

**标准（D1–D4）：** 主标准 = 第三方 Mortal 权重 v3（主）；官方 4.1 系列为条件性辅参照。Mortal **只作参照，不参与训练**。**不做任何 arena 类强度评测**（1v3 duplicate、段位战、胜率 / 顺位率等）。

**akochan（D6）：** 只用于 **top-1 与 top-k** 的抽样交叉验证；其输出是"局面评价值"（标量），不支撑 JSD / top-p / MRR。

**指标集（D7）：** 主指标 **top-1 一致率**；其余 **top-k、top-p、MRR、JSD**，另有 **preference-flip rate** 与**按合法动作数分层**（D13）。指标集以 `evaluation.md` D7 的表为准，增删须回写。

**候选集重评（D13）：** 当读取层对多个候选给出相近概率时，**保留高置信候选、把选项集缩小到该子集，再用同一个模型重做一次决策**，报 preference-flip rate 并按合法动作数分层。它测的是**选项集组成变化下的稳定性**，与已排除的"顺序翻转率"（同一选项集内的排列敏感性）不是同一件事。

**不使用 Q 值的数值（D5）：** 只用参照的**排序**，不用参照的**数值**——顺序类指标稳健，分布类指标（JSD）需带声明。

**标尺线（D8）：** 四格参照对之间的对照，用于解读主指标数值的高低；其中"牌效启发式 vs Mortal"这一格同时是 proposal 的成功门槛。

**口径（`labels.md` D2）：** 一律写「对 Mortal 决策的贴合度」，不写「打牌水平 / 强度」；报告须显式声明 Mortal 的角色是**参照策略**。

**未决策：** k / p 取值（U1）、test 规模（U2）、参照输出的获取方式（U3）。

---

## 7. 实验阶梯

从便宜到贵，每一层都能独立出结果：

| 层 | 内容 |
|---|---|
| B0 | 随机弃牌 / 牌效启发式（不用 LLM，先跑出来当刻度） |
| B1 | Base 零样本：`raw` 模式 vs **`L0` 模式** |
| B2 | 序列化编码：**已定 = 结构化 JSON**（不做多套编码的对照） |
| B3 | few-shot（示例取自 train 划分） |
| B4 | 工具增强（把向听数 / 进张计算结果一并喂入） |
| B5 | 只训打分头（冻结 Base，训一个小排序头） |
| B6 | LoRA |
| B7 | FFT（视算力） |
| B8 | 候选集重评（高置信子集缩小选项集后重决策，评测期程序；`evaluation.md` D13） |

关键要求：**保留 B1 零样本臂**，否则后面各层的收益没有基准。

### 7.1 各层现状（2026-10-09）

**阶梯本身是提案，不是决策。** 各层的取舍分散在明细文档里，下表是索引。

| 层 | 现状 | 归属 |
|---|---|---|
| B0 | 「牌效启发式 vs Mortal」已纳入标尺线，并作为 proposal 的成功门槛之一；随机弃牌基线仍属提案 | `docs/evaluation.md` D8 |
| B1 | 已定：零样本臂用 `L0` | `docs/evaluation.md` D12 |
| B2 序列化编码 | **已定（2026-10-09）：结构化 JSON**；字段集暂不挑选；不做多套编码的对照臂 | `docs/decision-scope.md` U7、D10 |
| B3 few-shot | **待定**（另有已知障碍：AnyJev 官方声明它不支持在 `state` 里塞指令或示例，因此 few-shot 怎么实现需要专门验证） | 未纳入任何明细文档 |
| B4 工具增强 | **待定** | 未纳入任何明细文档 |
| B5 打分头 | **做**，定位为**诊断臂**，不作主结果 | `docs/model-and-training.md` D8 |
| B6 LoRA | 暂定为 SFT 方式，超参数待调 | `docs/model-and-training.md` D3、U2 |
| B7 FFT | **不做** | `docs/model-and-training.md` D6 |
| B8 候选集重评 | **做**（作为一条对照轴，2026-10-09 新增） | `docs/evaluation.md` D13 |

---

## 8. 可用资源与核实状态

### 8.1 AnyJev（读取层）

| 项 | 内容 |
|---|---|
| 出处 | Nokia Applied Research + 腾讯混元 + 香港理工大学 |
| 地址 | GitHub `nokia-applied-research/AnyJev`；PyPI `anyjev` |
| 许可 | Apache-2.0（README 明示 "Not affiliated with TypeSafe AI or Jev"） |
| 论文 | arXiv 2610.00831（仓库引用；v1 2026-09-30，作者 Jiamu Zhang 等 9 人） |
| 机制 | 从 next-token logits 直接读 choice / yes_no / score，不做文本解析 |
| 模式 | `raw`（直接 softmax）；**`L0`（K 次选项轮换 + 去标签先验，无需标签）** |
| 自蒸馏权重 | HF `morriszjm/tacit-*`：1.7B / 2B / 4B / 8B / 9B（Qwen3 / Qwen3.5 基座） |
| 官方数字 | JevBench：Tacit-9B 0.823（+adaptive 0.887）、Tacit-4B 0.723（+adaptive 0.758）、Tacit-1.7B 0.619 |
| ⚠️ 分数一致性 | 8B 与 1.7B 的分数在 GitHub README 与 PyPI 上不一致（0.736 / 0.749；0.619 / 0.623）→ **引用时须带页面与日期** |
| 约束 | 必须能取到 logprobs；选项读取上限 26 项（弃牌候选 ≤ 14 种，够用） |
| 相关一手工作 | ACL 2025《Inferring from Logits…》（免解码候选选择的最佳实践）——见 `knowledge/jev-anyjev.md` §2.8 |

### 8.2 Mortal（主参照）

| 项 | 内容 |
|---|---|
| 代码 | 开源，**AGPL-3.0-or-later**（Rust + Python），GitHub `Equim-chan/Mortal` |
| 官方权重 | **作者从未发布**（2022-08-19 明确"没有公开计划"；仓库 Releases 为空；文档站 build 页不提权重获取） |
| 可用权重 | **HF `hhim8826/mortal3-b40c192`**（第三方自训的 Mortal v3） |
| 该权重文件 | `mortal.pth`（43 MB，推理专用，不能续训，SHA-256 已公开）；**`mortal.onnx`：`(obs, mask) → q values`，非法动作已置 `-inf`**；`grp.onnx`（顺位分布）；`tenpai.onnx`（他家中听牌判断） |
| 该权重参数 | ResNet 40 block × 192 通道 + dueling DQN，11.3M 参数；obs v3 编码 |
| 该权重训练 | 191,132 局凤凰桌牌谱，1 个 epoch，完成于 2023-03-25 |
| 该权重局限 | 模型卡自述：**绝对强度未知**，从未与官方 Mortal 发布版 / akochan / 人类对比过；模型卡**未单独授予许可** → 报告中不要称其为"官方 Mortal" |
| 输出语义 | `πτ(a\|s)`（softmax 动作概率）、`Q̂(s,a)`（Q 值）；官方 FAQ 提示非最优动作的 Q 值不一定可靠 |
| 协议 | mjai 是**对局级事件流**，不是单点何切 API —— 需从牌谱开头把事件喂到当前决策点 |
| 强度数字 | **没有任何可引用的绝对强度数字**（官方强度页只有自家模拟对战；作者 2022 年自述"超过 akochan、约与初版 Suphx 相当"；官方 AI 指南禁止 AI 进凤凰卓、且不受理 AI 专用 ID 申请） |

### 8.3 akochan（第二参照，仅 top-1 与 top-k）

| 项 | 内容 |
|---|---|
| 地址 | GitHub `critter-mj/akochan`（C++，mjai 兼容） |
| 输出 | 各候选动作的"局面评价值"（标量，**不是概率分布**） |
| 许可 | **自定义日文 EULA，非 OSI 许可**：私人使用范围内自由；**其输出（局面评价值）可转载/修改/发布，须注明使用了本程序**；再发布程序本体须附署名与条款且原则上不得修改 AI 部分；商用需作者许可 |
| ⚠️ 许可核实状态 | 条文结构与上述描述一致，但抓取工具解码异常（原文应为 Shift-JIS）；**引用具体条款前需本地以 UTF-8 打开仓库 `LICENSE` 复核** |
| 强度 | Mortal 之前的最强开源，弱于 Mortal |
| 已知缺陷 | 不擅长杠；极端局面数值稳定性问题；"最终 pt EV"取向偏激进（来自 mjai-reviewer FAQ） |
| 速度 | 检讨一个牌谱约 10–60 分钟（Mortal ≤ 10 秒）→ 只能抽样 |

### 8.4 其他

- `Equim-chan/mjai-reviewer`（Apache-2.0）：Mortal / akochan 的检讨前端，`-e` 选引擎
- 在线 `mjai.ekyu.moe`：粘牌谱链接出检讨报告，无 API、不能批量
- NAGA / MAKA / 極雀：均为商业检讨服务，**无公开 API**，无法批量取数
- Suphx：论文（arXiv 2003.13590），无官方代码与权重
- RiichiEnv（smly，Apache-2.0）、Mahjax（arXiv 2605.20577）：离线模拟环境候选
- `libriichi`：Mortal 的 Rust 核心库（**AGPL-3.0-or-later**），同时是 HF 数据集的加载 / 校验工具

---

## 9. 合规

**天凤牌谱条款要点**（`tenhou.net/sc/raw/` 官方条款页 + 2017-11-07 官方博客）：

- 不得用于开发 / 应用与天凤竞争的产品
- **不得用于"不经由天凤对局的服务"，有偿无偿均不行**
- 不得搭建让不特定多数人下载天凤牌谱的服务
- 应用于"一般麻将"需先联系 `support@c-egg.com` 咨询
- 自动下载技术规则：最短周期 20 分钟、**最多 1 个会话**、必须下载 `*.log.gz`；凤凰卓牌谱下载前需申请
- 牌谱著作权归天凤所有；牌谱可能无预告删除、格式可能无预告变更

**本项目的对应处理**（决策见 `data.md` D3、D4）：项目**不从天凤下载**牌谱，使用的是 HF 上的第三方派生数据集。对应地：

- **不公开分发**牌谱与任何派生数据；
- **不做**"不依赖天凤对局的在线服务 / API / demo"；
- **不做**与天凤竞争的产品；
- 是否给天凤发说明邮件：**不发**。

**关于数据集的来源说明：** 该数据集由**个人账号**发布，不是官方发布；卡片自述"除原始来源许可外未额外授予任何许可"→ 天凤条款继续适用；其实质是第三方二次分发，其获取过程本项目无法验证。本判断是分析，不是法律意见。

**Mortal 权重：** 流通的是第三方权重而非官方发布；报告须记录来源、版本与 SHA-256，并如实声明。

---

## 10. 来源

- AnyJev：https://github.com/nokia-applied-research/AnyJev ｜ https://pypi.org/project/anyjev/ ｜ https://arxiv.org/abs/2610.00831
- 免解码候选选择的最佳实践（ACL 2025，proposal [7]）：https://aclanthology.org/2025.acl-long.1589/
- Mortal：https://github.com/Equim-chan/Mortal ｜ https://mortal.ekyu.moe/ ｜ 强度数据 https://mortal.ekyu.moe/perf/strength.html ｜ 权重说明 https://gist.github.com/Equim-chan/cf3f01735d5d98f1e7be02e94b288c56
- Mortal 输出符号含义：https://github.com/Equim-chan/mjai-reviewer/blob/master/faq.md
- Mortal 社区权重：https://huggingface.co/hhim8826/mortal3-b40c192
- 牌谱数据集：https://huggingface.co/datasets/hhim8826/tenhou-houou-mjai
- 天凤条款：https://tenhou.net/sc/raw/ ｜ https://tenhou.net/man/ ｜ http://blog.tenhou.net/article/181504123.html
- akochan：https://github.com/critter-mj/akochan
- mjai-reviewer：https://github.com/Equim-chan/mjai-reviewer
- Suphx：https://arxiv.org/abs/2003.13590
- Mahjax：https://arxiv.org/abs/2605.20577
- RiichiEnv：https://github.com/smly/RiichiEnv
