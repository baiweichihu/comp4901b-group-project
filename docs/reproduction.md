# Reproduction and public-data boundaries

This repository contains research code and aggregate summaries. It does not distribute Tenhou logs, extracted decision points, train/dev/test splits, prediction rows, adapters, or base-model weights. These exclusions follow [`docs/data.md`](data.md) D3-D4. Do not commit real game states, game IDs, per-decision keys, manifests that identify private cohorts, GPU receipts, or outputs that embed state content.

## Code map

| Stage | Entry points | Notes |
|---|---|---|
| Parquet event replay and decision-point extraction | `scripts/extract_decision_points.py`, `scripts/parquet_to_jsonl.py`, `scripts/select_games.py` | Reads user-supplied licensed data. Outputs belong outside Git or under ignored `data/`. |
| Prompt/readout and baseline | `scripts/anyjev_readout.py`, `scripts/bench_arms.py`, `scripts/baseline_eff.py`, `scripts/mortal_reference.py` | Mock mode is CPU-capable; model scoring requires locally available model files and AnyJev dependencies. |
| LoRA training and merge | `scripts/train_lora.py`, `scripts/merge_lora.py` | GPU/model dependent. No model weights are included. |
| Visible discard facts | `scripts/discard_facts.py`, `scripts/eval_discard_facts.py` | Feature implementation and paired evaluation. See the local experiment reports for definitions and limitations; private run artifacts are not part of the public reproduction bundle. |
| Adaptive rotation | `scripts/rotation_batch_bench.py`, `scripts/summarize_rotation_bench.py`, `scripts/plot_rotation_thresholds.py` | These helpers accept user-supplied inputs. The private frozen-cohort runner, threshold lock, and predictions are not distributed. |

The modified decision-point extractor snapshots mutable fields at event time; `scripts/test_decision_snapshot.py` covers prefix equivalence. Training and evaluation code that imports AnyJev private/internal APIs may require adjustment when upstream versions change.

## Environment

The experiment reports identify PyTorch 2.8.0 (CUDA 12.8 build on the school node), AnyJev 0.3.0, Transformers 4.57.1, PEFT 0.17.1, Accelerate 1.15.0, and `mahjong` 2.3.0; they do not identify the Python version. The `mahjong` 2.3.0 package requires Python 3.10 or newer. These are observed dependency versions, not a complete lockfile or a guarantee of cross-platform reproducibility. A starter dependency list is in [`requirements-experiments.txt`](../requirements-experiments.txt); install a CUDA-compatible PyTorch build separately for your hardware.

Provide local paths explicitly. Keep downloaded datasets, generated samples, model caches, adapters, and outputs under `data/` or another ignored/private directory. The model identifier and adapter must be compatible with the upstream model's license and terms. The repository has no `LICENSE` file, so no open-source license is asserted for this project code; obtain project-owner agreement before assigning one.

## Minimal checks

```sh
python -m compileall -q scripts
PYTHONPATH=scripts python -m unittest scripts/test_decision_snapshot.py scripts/test_discard_facts.py
python scripts/anyjev_readout.py --help
python scripts/rotation_batch_bench.py --help
python scripts/summarize_rotation_bench.py --help
python scripts/plot_rotation_thresholds.py --help
```

The checks do not download data, load weights, or start GPU work. They validate syntax, pure-Python fixtures, and command-line parsing only. The formal experiment runners and full model evaluations still require the original private inputs and model files and have not been independently reproduced from this public bundle.
