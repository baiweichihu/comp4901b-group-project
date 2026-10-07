# COMP 4901B 小组项目

香港科技大学 COMP 4901B（Large Language Models, Fall 2026）课程项目，团队 3 人。

本仓库是团队协作空间：工作文档用中文，需要提交的产物用英文（放在 `submit/` 下）。

## 项目方向

以立直麻将的「何切」（该打哪张牌）决策作为探针，考察通用决策模型在领域专精任务上的表现。

当前工作方向：把结构化场况喂给开源小模型，用 AnyJev 从 next-token logits 读出候选弃牌的概率分布；以 Mortal 作为参照标准，比较零样本与经 SFT / LoRA 之后的贴合度。

**当前阶段：准备 Proposal。** 尚无实现代码，外部依赖尚未验证。方案细节与待定事项见 `docs/DESIGN.md`。

## 目录结构

```
.
├── README.md                      # 本文件：项目说明与文档地图
├── AGENTS.md                      # agent 协作约定（仅本机，不入库）
├── .agent/                        # agent 内部空间（仅本机，不入库）
├── docs/                          # 团队工作文档（中文）
│   ├── DESIGN.md                  # 设计稿：方案、数据、训练、评测、实验阶梯、待定事项
│   └── Proposal-Requirements.md   # 课程 PDF 中与 Proposal 相关的要求摘录
├── refs/                          # 课程原始材料（只读）
│   ├── COMP4901B_Course_Project_Overview.pdf
│   └── COMP4901B_Course_Project_Overview.txt
└── submit/                        # 需要提交的英文产物（需要时再建）
```

`AGENTS.md`、`.agent/` 与 `refs/COMP4901B_Course_Project_Overview.txt` 已加入 `.git/info/exclude`，仅本机可见，不会进入远程仓库。

## 文档约定

- 工作文档用中文，需要提交的产物用英文。
- 提交侧的事实以课程文件为准，即 `refs/COMP4901B_Course_Project_Overview.pdf`。

## 派生文件

`refs/COMP4901B_Course_Project_Overview.txt` 由课程 PDF 转出。PDF 更新后需要重新生成：

```powershell
pdftotext -layout -enc UTF-8 refs/COMP4901B_Course_Project_Overview.pdf refs/COMP4901B_Course_Project_Overview.txt
```
