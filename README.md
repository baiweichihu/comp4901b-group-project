# COMP 4901B Group Project

Course project for HKUST COMP 4901B (Large Language Models, Fall 2026), team of 3.

This repository is the team's working space: working documents are written in Chinese, deliverables to be submitted are written in English (under `submit/`).

## Project Direction

Using riichi mahjong discard decisions ("which tile to discard") as a probe, we study how a general-purpose model performs on a domain-specific task.

Current direction: feed the structured game state (**uniformly encoded as structured JSON**) to an open small model (Base = Qwen3-4B), use AnyJev to read out the probability distribution over candidate discards from next-token logits, and use **Mortal and similar models as reference strategies** to measure how closely the model's distribution over candidate tiles matches them, both zero-shot and after FT. Training labels come from **actual human discards** in the game logs. A separate robustness check: when the readout layer gives similar probabilities to several candidates, **shrink to the high-confidence subset and let the same model decide again**, checking whether the top choice flips (`docs/evaluation.md` D13).

**Current stage:** The Proposal was submitted on 2026-10-09; code and experiments have moved into the implementation and evaluation stage. Reproduction entry points, public data boundaries, and result summaries are in [`docs/reproduction.md`](docs/reproduction.md) and [`docs/public-results.md`](docs/public-results.md). Data, derived game logs, and model weights are not distributed with the repository.
**Document entry points:** For the overall overview and index of decided / open items, see `docs/DESIGN.md`; for the rationale and impact of each decision, see the corresponding detail document under `docs/` (see the directory tree below); for item-by-item progress in the current stage, see `TODO.md`.

## Directory Structure

```
.
├── README.md                      # This file: project overview and doc map
├── AGENTS.md                      # Agent collaboration conventions (local only, not in repo)
├── .agent/                        # Internal agent workspace (local only, not in repo)
├── TODO.md                        # Task list: item-by-item progress in the Proposal phase
├── docs/                          # Team working documents (Chinese)
│   ├── DESIGN.md                  # Overall design (overview): core question, approach skeleton, index of decided / open items
│   ├── ROADMAP.md                 # Step overview: implementation stages from Proposal to final report (used to discuss division of work)
│   ├── decision-scope.md          # Details: decision scope and legal action set
│   ├── data.md                    # Details: data sources, splits, removal of reference-model training data
│   ├── data-format.md             # Details: dataset event structure and field dictionary (measured)
│   ├── labels.md                  # Details: training labels and supervision source
│   ├── model-and-training.md      # Details: base model and training method
│   ├── evaluation.md              # Details: evaluation criteria, metrics and stratification
│   └── Proposal-Requirements.md   # Excerpts of the requirements relevant to the Proposal from the course PDF
├── scripts/                       # Data processing, training, baseline, and evaluation scripts
├── knowledge/                     # External knowledge base (local only, not in repo)
├── data/                          # Downloaded raw data and derived artifacts (local only, not in repo)
├── refs/                          # Original course materials (read-only)
│   └── COMP4901B_Course_Project_Overview.pdf
└── submit/                        # English deliverables to be submitted
    └── proposal/                  # proposal.tex (source of truth) + proposal.pdf (final 2-page PDF)
```

`AGENTS.md`, `.agent/`, `knowledge/`, and `data/` are listed in `.git/info/exclude`; they are local only and never enter the remote repository.

## Document Conventions

- Working documents are in Chinese; deliverables to be submitted are in English.
- Facts on the submission side follow the course files, i.e. `refs/COMP4901B_Course_Project_Overview.pdf`.
- `docs/DESIGN.md` is the **overview** (skeleton, index, external facts); the rationale and impact of each decision follow the corresponding detail document. **If the overview and a detail document conflict, the detail document wins.**
- Each detail document opens with a "**Quick check**" section: it lists only decided and open items (one per sentence), with no reasons.
- The body of a detail document **covers decided items only** (each with its rationale and impact); open items are all collected in one section, grouped by **blocking reason** (blocked on measurement / blocked on an upstream item / blocked on scale and compute), and must not be treated as settled.
- Decided items are numbered with `D`, open items with `U`, to ease cross-document references (e.g. `docs/data.md` U1).
- The **source of truth for deliverables is `submit/proposal/proposal.tex`**; `proposal.pdf` is compiled from it, so edit the tex first when changing content.
