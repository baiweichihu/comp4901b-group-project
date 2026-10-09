# TODO

**最后更新：** 2026-10-09  
**说明：** 本表是 Proposal 阶段的任务清单。已决策项的细节以 `docs/` 下的明细文档为准，不在这里重复依据。

## Proposal 阶段

| 序号 | 类别 | 内容 | 是否完成 | 备注 |
|---|---|---|---|---|
| 1 | 决策 | 确认 Mortal 是否也作为训练标签来源 | ☐ | **已定：Mortal 不参与训练**（`docs/labels.md` D1）。仍未定的是**是否额外加一个「Mortal 标签」对照臂** → `docs/labels.md` U1 |
| 2 | 决策 | 确认训练方式的边界：只做 LoRA / 打分头，还是包含 FFT | ☑ | 已定：SFT 暂定 LoRA、**不做 FFT**、做打分头诊断臂、训练循环自己写（`docs/model-and-training.md` D3、D6、D8、D9）。LoRA 超参数仍待调（U2） |
| 3 | 决策 | 确认决策范围先冻结到哪一类 | ☑ | 已定：研究对象 = 打牌（何切）；决策点 = 一次切牌之前的时刻；合法动作集 = 手牌中的牌种；副露后与岭上纳入；放弃立直宣言（`docs/decision-scope.md` D1–D9） |
| 4 | 决策 | 确认人类弃牌与 Mortal 的一致率怎么用 | ☑ | 已定：纳入「标尺线」（参照对之间的对照），见 `docs/evaluation.md` D8 |
| 5 | 决策 | 确认是否公开派生数据 / 代码 | ☑ | 已定：牌谱与派生数据不公开、不进 git（`docs/data.md` D3、D4）。**已落实**（2026-10-09）：根目录 `.gitignore` 已加入 `/data/`（此前只有 `.git/info/exclude`，仅本机生效） |
| 6 | 决策 | 确认是否给天凤发申请邮件 | ☑ | 已定：**不发**。⚠️ 此决策与 `docs/data.md` §3 方案 B（自取凤凰卓归档）冲突，若要选 B 需重开 |
| 7 | 决策 | 确认最终报告语言 | ☐ | 提交产物用英文（见 `README.md`）；工作文档正文语言未定 |
| 8 | 核实 | 核实 Mortal 的强度数字 | ☑ | 已核实，**结论是没有可引用的数字**：官方强度页只有自家模拟对战、无与人类的对比；作者 2022 年自述「超过 akochan、约与初版 Suphx 相当」；官方 AI 指南禁止 AI 进凤凰卓、且不受理 AI 专用 ID。引用时只能如实说明这一点 |
| 9 | 核实 | 核实 AnyJev 能否取到 next-token logprobs，以及 raw / L0 模式与 26 项选项上限 | ☑ | 已核实：可从 next-token logits 读出；`raw` / `L0` 两种模式；选项读取上限 26 项（弃牌候选 ≤ 14 种）。⚠️ vLLM 后端只读 top-20 logprobs，超出的标签记 0 |
| 10 | 核实 | 核实 Tacit 自蒸馏权重是否存在及其 JevBench 分数 | ☑ | 已核实：1.7B / 2B / 4B / 8B / 9B 五档均在。⚠️ 8B 与 1.7B 的分数在不同页面不一致，引用须带页面与日期 |
| 11 | 核实 | 核实社区 Mortal 权重 `hhim8826/mortal3-b40c192` 的输出语义、体积与许可 | ☑ | 已核实：`mortal.pth` / `mortal.onnx` / `grp.onnx` / `tenpai.onnx`；11.3M 参数；191,132 局训练、2023-03-25 完成；模型卡自述绝对强度未知；未单独授予许可 |
| 12 | 核实 | 核实 akochan 的自定义 EULA 条款 | ☑ | 已核实条文结构与描述一致（私人使用自由；输出可转载，须注明使用了本程序）。⚠️ 抓取工具解码异常（原文应为 Shift-JIS），引用具体条款前需本地以 UTF-8 打开仓库 `LICENSE` 复核 |
| 13 | 核实 | 核实天凤条款中与使用方式相关的条目 | ☑ | 已核实，要点与项目对应处理见 `docs/DESIGN.md` §9 |
| 14 | 核实 | 核实 HF 数据集 `hhim8826/tenhou-houou-mjai` 的实际行数、体积与可切分性 | ☑ | **已结案**（2026-10-08）：体积 = 24 shards 合计 6,751,867,634 字节 = 6.75 GB = 6.29 GiB，卡片两处数字是同一总量；可切分性实测（parquet / `iter_batches`）；单个 shard 实测 21,724 局，与按体积占比的估算法一致。逐局日期另有专条（#20） |
| 15 | 组内 | 确认组内基本信息：成员姓名或代号、算力预算 | ☑ | **已定**（2026-10-09）：成员 = Linfeng Li / Haoyang Pan / Ka Wang Mui，署名格式 `LI, Linfeng; PAN, Haoyang; MUI, Ka Wang`；算力 = **Colab 为主**（`docs/model-and-training.md` D5）。分工见 `submit/proposal/proposal.tex` §7（数据准备与推理/参照通路 = Linfeng Li；模型训练 = Haoyang Pan；评测 = Ka Wang Mui；proposal、环境与报告 = 三人共同） |
| 16 | 写作 | 写英文 Proposal（1–2 页，7 个固定标题），放到 `submit/` | ☑ | **已定稿并编译**（2026-10-09）：`submit/proposal/proposal.tex` + `proposal.pdf`，2 页、7 个固定标题、14 条引用。该目录只留 tex + 一份 pdf（旧稿 `CS4901B_project_proposal.pdf` 已由用户删除） |
| 17 | 写作 | 写完后自检：对照 Minimum technical expectations | ☑ | 2026-10-09 两轮对照（`docs/Proposal-Requirements.md` §5）。第一轮修正：补算力量级、dev 划分改为已定、licences 补两条（参照权重未授予许可、akochan 需署名）、引用题录与归属修正（[2][5][7][8]）并补 [10]–[12]。第二轮（与另一稿合并）：保留 JSD、打分头诊断臂与 Evaluation practice 段，新增「候选集重评」对照轴（`evaluation.md` **D13**）与 `preference-flip rate`、按合法动作数分层；引用按首现顺序重排为 14 条（新增 ACL 2025 的 Ma et al. 为 [7]）；版面压到 margin 0.68in / linespread 0.93 以守住 2 页 |
| 18 | 提交 | 提交 Proposal | ☑ | **已完成**（2026-10-09）：连同 `proposal.pdf`（2 页、7 个固定标题、14 条引用）提交到课程平台 |
| 19 | 文档 | 修正文档中与事实不符之处 | ☑ | 已做：`docs/DESIGN.md` 重写为「概览 + 索引」；`TODO.md`、`README.md` 更新；`docs/` 下 5 个明细文档改为**全小写文件名**并同步了全部引用；`docs/data.md` 的「未决策」按阻塞原因重组；`docs/RELATED-WORK.md` 删除（外部事实汇编移出团队文档）。保留项：`docs/Proposal-Requirements.md` 的截止日期以 2026-10-09 为准。**2026-10-09 追加**：按 proposal 定稿同步了 `docs/DESIGN.md`、`docs/data.md`、`docs/decision-scope.md`、`docs/ROADMAP.md`、`README.md`、`docs/Proposal-Requirements.md`（日期出处） |
| 20 | 实测 | 实测数据集是否含逐局日期 | ☑ | **已结案**（2026-10-08）：**没有逐局日期**。卡片 Schema 无时间戳列；实测 `start_game` 只有 `type` / `kyoku_first` / `aka_flag`，样本 16 种事件类型的字段并集无时间类字段。→ `docs/data.md` 方案 C 出局，方案 A 已选定（D6） |
| 21 | 实测 | 实测 AnyJev 的 `L0` 开销，以及「同一 state 挂多个问题」是否共享一次 prefill | ☐ | 影响零样本臂的成本估算（`docs/evaluation.md` D12） |
| 22 | 估算 | 统计打牌决策点总数，估 Colab 算力预算 | ☐ | 精确预算不再是提交阻塞项。**量级已写入 proposal**（2026-10-09）：1000 局抽样平均 509 个 `dahai`/局 → 语料约 1.1×10⁹ 个打牌事件（粗上界，未按 `docs/decision-scope.md` D8 的「合法动作数 > 1」过滤）；`L0` 单点成本 = K 次 prefill（K ≤ 14）。精确的决策点总数与实测开销仍待做，卡 `docs/data.md` U5 与 `docs/evaluation.md` U2 |
| 23 | 决策 | 确认参照输出的获取方式（v3 能否批量、v4.1 能否批量） | ☐ | `docs/evaluation.md` U3。其中「mjai 字段」这一半已完成（`docs/data-format.md`），剩下的「消费方式」仍待实现验证 |
| 24 | 核实 | 核对另外两个 source 谱系（nanfeng / akochan-reviewer）的事件字段与拼写差异 | ☐ | 已有 `data/raw/tenhou-00015.parquet` 与 `tenhou-new-00001.parquet`，脚本为 `scripts/inspect_events.py`；需给脚本补 source 计数与事件顺序比对，见 `docs/data-format.md` §6 N1 |
| 25 | 决策 | 确认状态序列化编码 | ☑ | **已定**（2026-10-09）：统一使用**结构化 JSON**；**字段集暂不挑选**（实现时再定）；**不做多套编码的对照臂** → `docs/DESIGN.md` §7 B2 原三候选结案，`docs/decision-scope.md` U7 改为「暂不挑选」 |
| 26 | 决策 | 确认 dev 划分与 train 侧时间边界 | ☑ | **已定**（2026-10-09）：dev = **从 train 中切一小块**（规模与切法未定，暂不明确）；train 含 `tenhou_new` 的 2026 段（晚于 test 全部时段）**接受**，写进 limitations → `docs/data.md` D7、D8 |
| 27 | 实现 | 候选集重评臂与对应指标 | ☐ | 当读取层对多个候选给出相近概率时，保留高置信子集、缩小选项集、用同一模型重决策一次；据 `docs/evaluation.md` **D13** 计算 `preference-flip rate` 并按合法动作数分层。依赖 #21（`L0` 开销实测）与 #23（参照输出通路）；proposal 已把它写成一条对照轴 |
