# COMP 4901B 课程项目 Proposal 要求

> 来源：`refs/COMP4901B_Course_Project_Overview.pdf`（共 3 页）  
> 课程：COMP 4901B Large Language Models, Fall 2026 · Prof. Yi R. (May) Fung  
> 本文档只收录 PDF 中与 **Proposal** 直接相关的条目，引号内为英文原文，中文为简短说明。

---

## 1. Proposal 的交付要求（PDF 第 2 页原文表格行）

| Date | Deliverable | What to submit | Course grade |
|---|---|---|---|
| 2026-10-09 | Project proposal | 1–2 pages; question, related work, baseline, resources, and evaluation plan | 2% |

> **日期出处（2026-10-09 记录）：** 本行日期取 **2026-10-09**（用户 2026-10-09 确认）。本机 `refs/COMP4901B_Course_Project_Overview.pdf` 该单元格印的是 `Oct. 1`；两份材料的其余里程碑日期（Sep. 24 / Oct. 29 / Nov. 24–26 / Dec. 4）一致，差异原因**未核实**。提交以 2026-10-09 为准。

---

## 2. 写作形式（PDF 第 2 页原文）

> **Proposal: make the comparison explicit**
>
> Use the following headings:

即：必须使用下面 7 个标题，把"对比"写明确。

---

## 3. 七个必需标题（原文逐条）

| 标题 | 原文说明 |
|---|---|
| **Problem and motivation** | What capability, limitation, or application will you investigate? |
| **Related work** | What are the closest methods, systems, and evaluation practices? |
| **Data or tasks** | Which inputs, benchmarks, users, or workflows will be studied? |
| **Method and baseline** | What will you change, and what is the controlled comparison? |
| **Evaluation** | Which metrics and examples could support or falsify the claim? |
| **Resources and risks** | Which models, APIs, tools, compute, data licenses, and costs are expected? |
| **Work plan** | What is the minimum viable pipeline for the milestone, and who owns each part? |

---

## 4. 一句自检（PDF 第 3 页原文）

> **⚠️ 2026-10-08 更新：** 依教授当日答复，本节所述要求**已删除、不再适用**——Proposal 不再需要写这句填空，budget 也不再是它的阻塞项。以下 PDF 原文摘录保留，供日后核对课程材料。
>
> 两条边界：
> 1. `Resources and risks` 这个标题本身仍要求说明 compute（PDF 第 2 页该标题的说明为 "Which models, APIs, tools, compute, data licenses, and costs are expected?"），因此算力仍需给一个量级说法，只是不必凑出精确数字；
> 2. 本节作废不影响 §5 的 `Minimum technical expectations`，那些条目仍然适用。

> Complete this sentence:
>
> On ______, our change ______ should improve or reveal ______ relative to ______, measured by ______ under a budget of ______.
>
> If the baseline, measurement, or budget is vague, narrow the project before increasing model scale.

---

## 5. 背景要求（PDF 第 1 页原文）

**团队规模：** "Form teams of two or three"

**定位：** "The capstone asks you to build and evaluate an LLM method, system, or analysis around one testable question. The goal is not to assemble the largest model or spend the most compute. The goal is to make a careful claim, compare against a meaningful baseline, and produce evidence that another team could reproduce. You may use open-weight models, APIs, retrieval systems, tools, parameter-efficient tuning, or compact locally runnable models. Projects that reveal a limitation or negative result through strong evaluation are welcome."

**三条赛道（choose a project track）：**

1. "Model adaptation or learning. Study prompting, supervised fine-tuning, preference optimization, distillation, synthetic data, reasoning, efficiency, or another adaptation method."
2. "LLM systems and agents. Build and evaluate a retrieval, tool-use, multi-agent, multimodal, or workflow system on realistic tasks."
3. "Evaluation, reliability, or safety. Design a benchmark or analysis of factuality, robustness, calibration, bias, privacy, security, interpretability, or human-AI interaction."

> "Other directions are welcome when the project has a clear connection to large language models and an evaluation plan that fits the available time and resources."

**最低技术要求（"Every project must include:"，PDF 第 1 页）**

- a precise research question or success criterion;
- at least one non-trivial baseline and one controlled comparison, ablation, or counterfactual;
- a documented dataset or task suite with a train/development/test separation when applicable;
- justified automatic metrics plus qualitative inspection; human evaluation when the claim requires it;
- saved prompts, configurations, model/API versions, seeds, and evaluation code;
- a cost and compute statement, failure analysis, limitations, and responsible-use discussion.

> 注：PDF 未写明这些条目必须逐条出现在 Proposal 里。是否逐条对照，由你判断。

---

## 6. 边界条件（PDF 第 3 页原文）

> Projects that interact with real users, personal data, external accounts, or consequential tools must be discussed with the instructor before data collection or deployment.

