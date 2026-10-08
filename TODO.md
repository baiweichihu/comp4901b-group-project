# TODO

**最后更新：** 2026-10-08  
**说明：** 本表是 Proposal 阶段的任务清单。已决策项的细节以 `docs/` 下的明细文档为准，不在这里重复依据。

## Proposal 阶段

| 序号 | 类别 | 内容 | 是否完成 | 备注 |
|---|---|---|---|---|
| 1 | 决策 | 确认 Mortal 是否也作为训练标签来源 | ☐ | **已定：Mortal 不参与训练**（`docs/labels.md` D1）。仍未定的是**是否额外加一个「Mortal 标签」对照臂** → `docs/labels.md` U1 |
| 2 | 决策 | 确认训练方式的边界：只做 LoRA / 打分头，还是包含 FFT | ☑ | 已定：SFT 暂定 LoRA、**不做 FFT**、做打分头诊断臂、训练循环自己写（`docs/model-and-training.md` D3、D6、D8、D9）。LoRA 超参数仍待调（U2） |
| 3 | 决策 | 确认决策范围先冻结到哪一类 | ☑ | 已定：研究对象 = 打牌（何切）；决策点 = 一次切牌之前的时刻；合法动作集 = 手牌中的牌种；副露后与岭上纳入；放弃立直宣言（`docs/decision-scope.md` D1–D9） |
| 4 | 决策 | 确认人类弃牌与 Mortal 的一致率怎么用 | ☑ | 已定：纳入「标尺线」（参照对之间的对照），见 `docs/evaluation.md` D8 |
| 5 | 决策 | 确认是否公开派生数据 / 代码 | ☑ | 已定：牌谱与派生数据不公开、不进 git（`docs/data.md` D3、D4）。⚠️ D4 要求的根目录 `.gitignore` 覆盖 `/data/` **尚未落实**（目前只有 `.git/info/exclude`） |
| 6 | 决策 | 确认是否给天凤发申请邮件 | ☑ | 已定：**不发**。⚠️ 此决策与 `docs/data.md` §3 方案 B（自取凤凰卓归档）冲突，若要选 B 需重开 |
| 7 | 决策 | 确认最终报告语言 | ☐ | 提交产物用英文（见 `README.md`）；工作文档正文语言未定 |
| 8 | 核实 | 核实 Mortal 的强度数字 | ☑ | 已核实，**结论是没有可引用的数字**：官方强度页只有自家模拟对战、无与人类的对比；作者 2022 年自述「超过 akochan、约与初版 Suphx 相当」；官方 AI 指南禁止 AI 进凤凰卓、且不受理 AI 专用 ID。引用时只能如实说明这一点 |
| 9 | 核实 | 核实 AnyJev 能否取到 next-token logprobs，以及 raw / L0 模式与 26 项选项上限 | ☑ | 已核实：可从 next-token logits 读出；`raw` / `L0` 两种模式；选项读取上限 26 项（弃牌候选 ≤ 14 种）。⚠️ vLLM 后端只读 top-20 logprobs，超出的标签记 0 |
| 10 | 核实 | 核实 Tacit 自蒸馏权重是否存在及其 JevBench 分数 | ☑ | 已核实：1.7B / 2B / 4B / 8B / 9B 五档均在。⚠️ 8B 与 1.7B 的分数在不同页面不一致，引用须带页面与日期 |
| 11 | 核实 | 核实社区 Mortal 权重 `hhim8826/mortal3-b40c192` 的输出语义、体积与许可 | ☑ | 已核实：`mortal.pth` / `mortal.onnx` / `grp.onnx` / `tenpai.onnx`；11.3M 参数；191,132 局训练、2023-03-25 完成；模型卡自述绝对强度未知；未单独授予许可 |
| 12 | 核实 | 核实 akochan 的自定义 EULA 条款 | ☑ | 已核实条文结构与描述一致（私人使用自由；输出可转载，须注明使用了本程序）。⚠️ 抓取工具解码异常（原文应为 Shift-JIS），引用具体条款前需本地以 UTF-8 打开仓库 `LICENSE` 复核 |
| 13 | 核实 | 核实天凤条款中与使用方式相关的条目 | ☑ | 已核实，要点与项目对应处理见 `docs/DESIGN.md` §9 |
| 14 | 核实 | 核实 HF 数据集 `hhim8826/tenhou-houou-mjai` 的实际行数、体积与可切分性 | ☑ | **已结案**（2026-10-08）：体积 = 24 shards 合计 6,751,867,634 字节 = 6.75 GB = 6.29 GiB，卡片两处数字是同一总量；可切分性实测（parquet / `iter_batches`）；单个 shard 实测 21,724 局，与按体积占比的估算法一致。逐局日期另有专条（#20） |
| 15 | 组内 | 确认组内基本信息：成员姓名或代号、算力预算 | ☐ | 算力已定：**Colab 为主**（`docs/model-and-training.md` D5，2026-10-08 措辞由「统一使用」更新为「为主」）。Work plan 需要写 who owns each part |
| 16 | 写作 | 写英文 Proposal（1–2 页，7 个固定标题），放到 `submit/` | ☐ | 截止 2026-10-09；Resources 一节按核实状态逐项标注 |
| 17 | 写作 | 写完后自检：对照 Minimum technical expectations | ☐ | 原「补全课程要求的自检句」一项**已删除**（教授 2026-10-08 答复，见 `docs/Proposal-Requirements.md` §4） |
| 18 | 提交 | 提交 Proposal | ☐ | |
| 19 | 文档 | 修正文档中与事实不符之处 | ☑ | 已做：`docs/DESIGN.md` 重写为「概览 + 索引」；`TODO.md`、`README.md` 更新；`docs/` 下 5 个明细文档改为**全小写文件名**并同步了全部引用；`docs/data.md` 的「未决策」按阻塞原因重组；`docs/RELATED-WORK.md` 删除（外部事实汇编移出团队文档）。保留项：`docs/Proposal-Requirements.md` 的截止日期以 2026-10-09 为准 |
| 20 | 实测 | 实测数据集是否含逐局日期 | ☑ | **已结案**（2026-10-08）：**没有逐局日期**。卡片 Schema 无时间戳列；实测 `start_game` 只有 `type` / `kyoku_first` / `aka_flag`，样本 16 种事件类型的字段并集无时间类字段。→ `docs/data.md` 方案 C 出局，剩 A / B 待选（`docs/data.md` U1） |
| 21 | 实测 | 实测 AnyJev 的 `L0` 开销，以及「同一 state 挂多个问题」是否共享一次 prefill | ☐ | 影响零样本臂的成本估算（`docs/evaluation.md` D12） |
| 22 | 估算 | 统计打牌决策点总数，估 Colab 算力预算 | ☐ | **不再是 Proposal 的阻塞项**（自检句已删，见 `docs/Proposal-Requirements.md` §4），但仍卡着 `docs/data.md` U5 与 `docs/evaluation.md` U2。**已有抽样下界**：1000 局样本平均 509 个 `dahai`/局 → 全量约 1.1×10⁹ 个打牌事件（粗估，未按 `docs/decision-scope.md` D8 的"合法动作数 > 1"过滤） |
| 23 | 决策 | 确认参照输出的获取方式（v3 能否批量、v4.1 能否批量） | ☐ | `docs/evaluation.md` U3。其中"mjai 字段"这一半已完成（`docs/data-format.md`），剩下的"消费方式"仍待实现验证 |
| 24 | 核实 | 核对另外两个 source 谱系（nanfeng / akochan-reviewer）的事件字段与拼写差异 | ☐ | 已有 `data/raw/tenhou-00015.parquet` 与 `tenhou-new-00001.parquet`，脚本为 `scripts/inspect_events.py`；需给脚本补 source 计数与事件顺序比对，见 `docs/data-format.md` §6 N1 |
