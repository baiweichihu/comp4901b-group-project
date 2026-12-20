# Held-out smoke test

The team repository excludes `data/`. The [upstream Hugging Face release](https://huggingface.co/datasets/hhim8826/tenhou-houou-mjai/tree/main/data) lists six `tenhou-release-*.parquet` shards for the later archive. Read the [dataset card](https://huggingface.co/datasets/hhim8826/tenhou-houou-mjai) for the source terms. Keep the logs, adapter, and predictions in private cluster storage.

Run the download on a cluster node with outbound access, from the project root. This command uses the [Hugging Face CLI](https://huggingface.co/docs/huggingface_hub/guides/cli) and fetches one shard for a pipeline check.

```bash
hf download hhim8826/tenhou-houou-mjai \
  data/tenhou-release-00000.parquet --repo-type dataset --local-dir data/raw

python scripts/extract_decision_points.py \
  --raw-dir data/raw/data --sources tenhou_to_mjai \
  --only tenhou-release-00000 --max-samples 300 \
  --out data/processed/test-smoke-candidates.jsonl.gz
```

Retain up to 100 free-choice positions for the benchmark.

```bash
python - <<'PY'
import gzip
import json
from itertools import islice

with gzip.open("data/processed/test-smoke-candidates.jsonl.gz", "rt") as source:
    rows = map(json.loads, source)
    eligible = (
        row for row in rows
        if row["source"] == "tenhou_to_mjai"
        and len(row["legal"]) > 1
        and not row["input"]["reach"][row["input"]["self"]]
    )
    selected = list(islice(eligible, 100))
if not selected:
    raise SystemExit("No eligible test positions")
with open("data/processed/test-smoke.jsonl", "w") as output:
    for row in selected:
        output.write(json.dumps(row) + "\n")
print(f"Selected {len(selected)} smoke-test positions")
PY
```

Use the team's compatible environment with PyArrow for extraction and AnyJev, Transformers, PEFT, and PyTorch for GPU inference. Ensure the Qwen3-0.6B base model is accessible and point to the supplied adapter directory on the cluster.

```bash
python scripts/eval_with_adapter.py \
  --base Qwen/Qwen3-0.6B \
  --adapter /path/to/qwen3-0.6b-full-1ep-step104702 \
  --data data/processed/test-smoke.jsonl \
  --outdir data/processed/test-smoke-0.6b --arms l0none
```

Save the console timings, `summary.md`, and `l0none.jsonl`. This pilot uses the first eligible positions in one shard. Use its runtime to size the evaluation, then select a fixed sample across the test games, verify game IDs are disjoint from training and development, and score the model and B0 on the same positions. Report the sampled results and their coverage.
