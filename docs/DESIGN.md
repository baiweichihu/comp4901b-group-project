# DESIGN —— 小模型 + AnyJev 走 AI 麻将路线

**最后更新：** 2026-10-07
**状态：** 设计稿，尚未写实现代码
**规则：** 本文记录的是用户已确认的设计；带 `[待定]` 的条目由用户决定，不要替用户拍板。

---

## 1. 核心问题

**「小模型 + AnyJev」这条路，适不适合走 AI 麻将（何切）？**

拆成三个可回答的子问题：

1. 一个通用小模型，在把决策问题正确喂给它之后，**能不能打**？（零样本能到什么水平）
2. 用牌谱监督训练之后，**能提升多少**？提升的上限在哪？
3. 在有限算力（单卡级）下，这条路线**值不值得继续投入**？

评测的最终指向只有一个：**让模型更会打牌**。与"像不像人类"无关。

---

## 2. 方案骨架

```
结构化场况 X  ──►  小模型 + AnyJev（读取层）  ──►  候选弃牌的概率分布  ──►  弃牌决策
                        ▲
                        │
              SFT / LoRA / FFT（用 train 牌谱）
```

| 组件 | 设定 |
|---|---|
| **X** | 结构化场况（自摸牌、手牌、牌河、副露、宝牌、点数、巡目、场况等） |
| **y** | 弃牌决策 |
| **Base** | 开源小模型（Qwen3 系列等）+ **AnyJev 作为读取层**：把候选牌当选项，从 next-token logits 读出概率分布 |
| **训练** | 在 train 牌谱上做 SFT / LoRA；小模型可考虑 FFT |
| **评测** | 在 test 牌谱上，以 **Mortal 为正确选项（天理）** 算贴合度；**akochan 作第二标准** |

### 2.1 为什么这条路线成立（工作假设）

- 用的是**高段位、高质量牌谱**，默认这些对局**接近理想**，因此可以作为监督来源。
- **Mortal 视为正确选项 / 天理**。train 与 test 是**两组不同的数据**，因此用 Mortal 训练、再用 Mortal 评测，不构成问题。

---

## 3. 数据

### 3.1 来源

**首选：** HF `hhim8826/tenhou-houou-mjai`

| 项 | 值 |
|---|---|
| 内容 | 天凤凤凰桌（鳳凰卓）牌谱 |
| 规模 | 卡片标称 2,120,954 行（正文另称去重后 1,619,230 局，两个数字对不上，用时自己 count 一遍） |
| 时间 | 2015-01-01 ~ 2026-09-10，连续 |
| 格式 | Parquet，`events` 字段为 mjai 事件流（首事件 `start_game`、末事件 `end_game`） |
| 体积 | 约 6.3 GB（24 shard） |
| 构成 | 全部四人麻将、全部带赤牌；半庄 98.59%、东风 1.41% |
| 隐私处理 | 已删除 `start_game` 中的 `names` 字段；原牌谱 ID 被内容哈希替换 |
| 可直接喂 | Mortal / `libriichi` 的 `GameplayLoader` |

**备选：** Kaggle `Tenhou Log 2023 & 2024`；`NikkeTryHard/tenhou-to-mjai`（年度存档，2026-09 起 torrent 分发）。

### 3.2 划分

- **按对局划分**，不要按决策点划分（同一局相邻状态会泄漏）。
- 可考虑**按时间段切**（如早年训练、近年评测），作为更严格的泛化测试。

### 3.3 决策范围

建议先冻结为单一决策类型（如"摸牌后的弃牌"），再逐步扩展。理由：不同决策类型的合法动作空间结构不同，混在一起会让状态 schema 与合法集构造的复杂度上升，且消融结果不易解释。

---

## 4. 训练标签

**已定：** 用 **(a) 人类弃牌** —— 直接取牌谱中玩家的实际弃牌。

| 选项 | 说明 |
|---|---|
| **(a) 人类弃牌** | 直接取牌谱中玩家的实际弃牌（**已采用**） |
| **(b) Mortal 弃牌** | 用 Mortal 在 train 划分上跑出的 top-1（或 Q 值）作为正解 |

若用 (b)：Mortal 只跑 **train** 划分，test 划分的标签由你自己独占使用（用于评测）。
Mortal 是否也作为标签来源，见 §10。

---

## 5. 训练

| 方式 | 大致显存（供参考，取决于序列长度 / batch / 优化器实现） |
|---|---|
| LoRA，4B | 16–24 GB |
| FFT，1.7B | 约 25–30 GB（需 8-bit optimizer + gradient checkpointing） |
| FFT，4B | 约 60–70 GB |

- 由于要读 logprobs，Base 必须本地跑开源权重（闭源 API 不适用）。
- AnyJev 的 `L0` 模式靠 K 次选项轮换消除位置偏置，推理开销约为 K 倍；官方另有 `adaptive_shifts` 无标签校准，可降低轮换次数。

---

## 6. 评测

### 6.1 标准

| 角色 | 用什么 | 说明 |
|---|---|---|
| **主标准** | **Mortal**（正确选项 / 天理） | 在 **test** 划分上算贴合度 |
| **第二标准** | **akochan** | 作为第二个独立引擎，用于交叉验证结论 |
| **人类弃牌** | **test** 划分中玩家的实际弃牌 | 算模型与人类决策的一致率 |

人类弃牌在 **train** 划分上用作训练标签（§4），在 **test** 划分上用作评测标准。人类弃牌与 Mortal 之间的一致率怎么用，见 §10。

### 6.2 指标

| 指标 | 说明 |
|---|---|
| top-1 一致率 | 与 Mortal / akochan / 人类弃牌 各算一次 |
| top-k 一致率 | 用于观察"接近但没命中"的情况 |
| 分布距离（JSD） | AnyJev 天然输出候选概率分布，可直接比 |
| Q 上的损失 | Mortal 的 `Q̂(s,a)` 可用时，算"模型选的牌相对 Mortal top-1 的 Q 差" |

### 6.3 分层

平均数字容易掩盖差异，建议在 test 上至少按这些维度分开报：巡目（早/中/晚）、向听数、自己立直后、被立直、门清/副露。

### 6.4 口径表述（供写报告时参考）

因为标准定在 Mortal 上，结论宜写成**「模型对 Mortal 决策的贴合度」**，而不是「模型打牌水平」——前者是本文实测到的量，后者需要额外论证。这是表述层面的区分，不影响方案本身。

---

## 7. 实验阶梯

从便宜到贵，每一层都能独立出结果：

| 层 | 内容 |
|---|---|
| B0 | 随机弃牌 / 牌效启发式（不用 LLM，先跑出来当刻度） |
| B1 | Base 零样本：`raw` 模式 vs **`L0` 模式** |
| B2 | 序列化编码（扁平文本 / 结构化 JSON / 紧凑定长） |
| B3 | few-shot（示例取自 train 划分） |
| B4 | 工具增强（把向听数 / 进张计算结果一并喂入） |
| B5 | 只训打分头（冻结 Base，训一个小排序头） |
| B6 | LoRA |
| B7 | FFT（视算力） |

关键要求：**保留 B1 零样本臂**，否则后面各层的收益没有基准。

---

## 8. 已核实的可用资源

### 8.1 AnyJev（读取层）

| 项 | 内容 |
|---|---|
| 出处 | Nokia Applied Research + 腾讯混元 + 香港理工大学 |
| 地址 | GitHub `nokia-applied-research/AnyJev`；PyPI `anyjev` |
| 许可 | Apache-2.0（README 明示 "Not affiliated with TypeSafe AI or Jev"） |
| 论文 | arXiv 2610.00831（仓库引用） |
| 机制 | 从 next-token logits 直接读 choice / yes_no / score，不做文本解析 |
| 模式 | `raw`（直接 softmax）；**`L0`（K 次选项轮换 + 去标签先验，无需标签）** |
| 自蒸馏权重 | HF `morriszjm/tacit-*`：1.7B / 2B / 4B / 8B / 9B（Qwen3 / Qwen3.5 基座） |
| 官方数字 | JevBench：Tacit-9B 0.823（+adaptive 0.887）、Tacit-4B 0.723（+adaptive 0.758）、Tacit-1.7B 0.619 |
| 约束 | 必须能取到 logprobs；选项读取上限 26 项（弃牌候选 ≤ 14 种，够用） |

### 8.2 Mortal（主标准）

| 项 | 内容 |
|---|---|
| 代码 | 开源，**AGPL-3.0-or-later**（Rust + Python），GitHub `Equim-chan/Mortal` |
| 官方权重 | **作者从未发布**（2022-08-19 明确"没有公开计划"；仓库 Releases 为空；文档站 build 页不提权重获取） |
| 可用权重 | **HF `hhim8826/mortal3-b40c192`**（第三方自训的 Mortal v3） |
| 该权重文件 | `mortal.pth`（43 MB，推理专用，不能续训，SHA-256 已公开）；**`mortal.onnx`：`(obs, mask) → q values`，非法动作已置 `-inf`**；`grp.onnx`（顺位分布）；`tenpai.onnx`（他家中听牌判断） |
| 该权重参数 | ResNet 40 block × 192 通道 + dueling DQN，11.3M 参数；obs v3 编码 |
| 该权重训练 | 191,132 局凤凰桌牌谱，1 个 epoch |
| 该权重局限 | 模型卡自述：**只有相对强度，从未与官方 Mortal 发布版 / akochan / 人类对比过** → 报告中不要称其为"官方 Mortal" |
| 输出语义 | `πτ(a\|s)`（softmax 动作概率）、`Q̂(s,a)`（Q 值，Mortal 的优化目标是 `Φ_{k+1} − Φ_k`）；官方 FAQ 提示非最优动作的 Q 值不一定可靠 |
| 协议 | mjai 是**对局级事件流**，不是单点何切 API —— 需从牌谱开头把事件喂到当前决策点 |

### 8.3 akochan（第二标准）

| 项 | 内容 |
|---|---|
| 地址 | GitHub `critter-mj/akochan`（C++，mjai 兼容） |
| 输出 | 各候选动作的"局面评价值" |
| 许可 | **自定义日文 EULA，非 OSI 许可**：私人使用范围内自由；**其输出（局面评价值）可转载/修改/发布，须注明使用了本程序**；再发布程序本体须附署名与条款且原则上不得修改 AI 部分；商用需作者许可 |
| 强度 | Mortal 之前的最强开源，弱于 Mortal |

### 8.4 其他

- `Equim-chan/mjai-reviewer`（Apache-2.0）：Mortal / akochan 的检讨前端，`-e` 选引擎
- 在线 `mjai.ekyu.moe`：粘牌谱链接出检讨报告，无 API、不能批量
- NAGA / MAKA / 極雀：均为商业检讨服务，**无公开 API**，无法批量取数
- Suphx：论文（arXiv 2003.13590），无官方代码与权重
- RiichiEnv（smly，Apache-2.0）、Mahjax（arXiv 2605.20577）：离线模拟环境候选

---

## 9. 合规

**天凤条款**（`tenhou.net/sc/raw/` 为牌谱下载页的官方条款页 + 2017 官方博客）：

- 个人按规定下载允许；一般使用不需要单独申请
- 不得用于开发 / 应用与天凤竞争的产品
- **不得用于"不经由天凤对局的服务"，有偿无偿均不行**
- 不得搭建让不特定多数人下载天凤牌谱的服务
- 应用于"一般麻将"需先联系 `support@c-egg.com` 咨询
- 下载凤凰卓牌谱前需申请（官方会查看下载履历）
- 自动下载技术规则：最短周期 20 分钟、**最多 1 个会话**、必须下载 `*.log.gz`
- 牌谱著作权归天凤所有；牌谱可能无预告删除、格式可能无预告变更

**关于 §3.1 那个 HF 数据集：**

- 上传者 `hhim8826` 是**个人账号**，无机构归属，**不是官方发布**
- 数据集卡片自述："除原始来源许可外，本数据集未额外授予任何许可" → 使用它时天凤条款仍然适用
- 不要把全量数据二次转发，避免成为二次分发者

**Mortal 权重：** 流通的是第三方权重而非官方发布，建议记录来源、版本与 SHA-256，并在报告中如实声明。

---

## 10. `[待定]` 事项（由用户决定）

| # | 事项 |
|---|---|
| 1 | Mortal 是否也作为训练标签来源（§4；人类弃牌已采用） |
| 2 | 是否做 FFT，还是只做 LoRA / 打分头（§5、§7 B6/B7） |
| 3 | 决策范围先冻结到哪一类（§3.3） |
| 4 | 是否公开派生数据 / 代码，以及公开到什么程度（§9） |
| 5 | 是否给天凤发申请邮件（§9） |
| 6 | 团队构成与可用硬件（有没有 ≥ 16 GB 显存单卡） |
| 7 | 最终报告语言（中 / 英） |
| 8 | 人类弃牌与 Mortal 的一致率怎么用：作为实验阶梯里的标尺线写进文档，还是只在实测时跑一次（§6.1、§7） |
| 9 | 是否核实 Mortal 的强度数字（进 Proposal 引用前） |

---

## 11. 来源

- AnyJev：https://github.com/nokia-applied-research/AnyJev ｜ https://pypi.org/project/anyjev/
- Mortal：https://github.com/Equim-chan/Mortal ｜ https://mortal.ekyu.moe/ ｜ 强度数据 https://mortal.ekyu.moe/perf/strength.html ｜ 权重说明 https://gist.github.com/Equim-chan/cf3f01735d5d98f1e7be02e94b288c56
- Mortal 输出符号含义：https://github.com/Equim-chan/mjai-reviewer/blob/master/faq.md
- Mortal 社区权重：https://huggingface.co/hhim8826/mortal3-b40c192
- 牌谱数据集：https://huggingface.co/datasets/hhim8826/tenhou-houou-mjai
- 天凤条款：https://tenhou.net/sc/raw/ ｜ https://tenhou.net/man/ ｜ http://blog.tenhou.net/article/181504123.html
- akochan：https://github.com/critter-mj/akochan
- mjai-reviewer：https://github.com/Equim-chan/mjai-reviewer
- Suphx：https://arxiv.org/abs/2003.13590
- Mahjax：https://arxiv.org/abs/2605.20577
