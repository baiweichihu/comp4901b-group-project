# Public aggregate results

This page records headline aggregate results from the team's experiment reports. It intentionally excludes game IDs, state rows, per-decision predictions, dataset manifests and model weights. Results are conditional on the described private cohorts and hardware; they do not establish Mahjong game win-rate effects.

## Discard facts and model size

The 0.6B handoff adapter scored 1,915/2,800 human decisions (68.39%) with the original prompt and 1,873/2,800 (66.89%) with the visible-facts prompt. The augmented input changed 244 choices; the net human-match change was −42. On the separate 0.6B continued-adapter comparison, facts changed 251 choices and net human matches decreased by 28/2,800 (−1.00 percentage point). The paired continuation is an experiment, not an endorsed training recipe.

For Qwen3-4B adaptive-rotation transfer, the independent 2,000-game sample produced 1,206/2,000 human matches (60.30%) for full rotation and 992/2,000 (49.60%) for B0. The G2-98 policy produced 1,218/2,000 (60.90%) human matches, agreed with full rotation on 97.45%, and averaged 3.350 rotations. Its paired human-hit interval versus full rotation included zero. This is a single RTX 2080 Ti evaluation and its measured throughput is hardware- and batching-specific.

The corrected 0.6B independent retest used a different cohort and must not be pooled or described as the same per-game comparison as the 4B experiment. It reported 68.90% human hit for all-K and 69.05% for G2-98; paired differences from all-K were small and their intervals included zero. That test reused the first rebuilt 2,000-game cohort, not the later experiment-four sample. See the internal reports for protocol, audits, and limitations before using these values in a paper.

## Feature utilization analysis

On the fixed development cohort, the 0.6B continued model's joint shanten/ukeire choice rate was 73.00% with original prompts and 73.64% with facts; human choices were 68.96%, while historical B0 was 90.39%. Shuffling all three candidate-level fact fields changed 4/2,800 model choices. This small response is evidence about this prompt/model/cohort only; it does not prove correct reasoning or whole-game skill.

## Interpretation and provenance

The reports identify multiple distinct cohorts: a 2,800-point development cohort, a corrected 0.6B independent cohort, and a separate 4B independent cohort. Do not combine their rows or treat their results as paired. Detailed aggregate tables and audit narratives remain in the local experiment reports; before publishing those reports, remove machine paths, host names, private run identifiers and any identifiers or hashes that reveal private cohort membership. The source reports and artifacts are not bundled here as a reproducibility package.
