#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""一次加载模型，跑完多个读出臂（raw / L0-content_free / L0-batch / L0-none）。

与 anyjev_readout.py 的区别：那边一个进程只做一个臂；这里共享同一个 HFBackend，
省掉重复的权重加载（集群上每次加载约 3 分钟）。

用法：
    python scripts/bench_arms.py --data dev-1000.jsonl --outdir ~/bench
    python scripts/bench_arms.py --data dev-1000.jsonl --limit 5 --arms raw,l0cf   # 冒烟

产物（outdir 下）：
    <arm>.jsonl    每条样本一行结果
    summary.md     各臂指标与耗时
"""

import argparse
import gzip
import json
import math
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# 臂名 -> (level, prior)
ARMS = {
    "raw": ("raw", "none"),
    "l0cf": ("L0", "content_free"),
    "l0batch": ("L0", "batch"),
    "l0none": ("L0", "none"),
}

QUESTION = (
    "Which tile do you discard? tehai is your own hand; melds and discards are the public melds "
    "and discards of all four seats (tiles null means a concealed kan whose tiles are hidden); "
    "dora_markers are dora indicator tiles; reach tells whether each seat has declared riichi."
)


def tile_type(pai: str) -> str:
    return pai[:-1] if pai.endswith("r") else pai


def build_state(sample: dict) -> str:
    return json.dumps(sample["input"], ensure_ascii=False, separators=(",", ":"))


def rank_of(label: str, distribution: dict) -> int:
    want = tile_type(label)
    for i, (tile, _) in enumerate(sorted(distribution.items(), key=lambda kv: -kv[1]), start=1):
        if tile == want:
            return i
    return len(distribution) + 1


def run_arm(arm, decider, Question, data_path, opener, limit, out_path, topk):
    n = 0
    hits = {k: 0 for k in topk}
    rr = 0.0
    t0 = time.time()
    with opener(data_path, "rt", encoding="utf-8") as fh, out_path.open("w", encoding="utf-8", newline="\n") as out:
        for line in fh:
            if limit and n >= limit:
                break
            sample = json.loads(line)
            q = Question.choice(QUESTION, sample["legal"], name="discard")
            result = decider.decide(build_state(sample), [q])["discard"]
            dist = dict(result.distribution)
            r = rank_of(sample["label"], dist)
            n += 1
            for k in topk:
                if r <= k:
                    hits[k] += 1
            rr += 1.0 / r
            out.write(
                json.dumps(
                    {
                        "game_id": sample["game_id"],
                        "kyoku_index": sample["kyoku_index"],
                        "self": sample["input"]["self"],
                        "n_legal": len(sample["legal"]),
                        "label": sample["label"],
                        "rank": r,
                        "level": result.level,
                        "distribution": dist,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    elapsed = time.time() - t0
    return {
        "arm": arm,
        "n": n,
        "topk": {k: (hits[k] / n if n else 0.0) for k in topk},
        "mrr": rr / n if n else 0.0,
        "seconds": elapsed,
        "per_decision": elapsed / n if n else 0.0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="多臂读出评测")
    ap.add_argument("--data", required=True)
    ap.add_argument("--outdir", default=str(REPO_ROOT / "data" / "processed" / "bench"))
    ap.add_argument("--arms", default="raw,l0cf,l0batch,l0none")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--topk", default="1,3,5")
    ap.add_argument("--model", default="Qwen/Qwen3-4B")
    ap.add_argument("--dtype", default="float16")
    args = ap.parse_args()

    arms = [a.strip() for a in args.arms.split(",") if a.strip()]
    for a in arms:
        if a not in ARMS:
            sys.exit(f"未知的臂：{a}（可选 {list(ARMS)}）")
    topk = [int(x) for x in args.topk.split(",")]

    data_path = Path(args.data)
    if not data_path.exists():
        sys.exit(f"数据不存在：{data_path}")
    opener = gzip.open if data_path.suffix == ".gz" else open

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    try:
        from anyjev import Decider, Question
        from anyjev.backends.hf import HFBackend
    except ImportError:
        sys.exit('缺少 anyjev：pip install "anyjev[hf]"')

    print(f"加载 {args.model}（dtype={args.dtype}），四臂共用这一次加载……", flush=True)
    t0 = time.time()
    backend = HFBackend(args.model, dtype=args.dtype)
    print(f"后端就绪，耗时 {time.time() - t0:.1f}s", flush=True)

    results = []
    for arm in arms:
        level, prior = ARMS[arm]
        decider = Decider(backend, level=level, prior=prior)
        print(f"\n=== 臂 {arm}（level={level}, prior={prior}）===", flush=True)
        res = run_arm(arm, decider, Question, data_path, opener, args.limit, outdir / f"{arm}.jsonl", topk)
        res["level"] = level
        res["prior"] = prior
        results.append(res)
        print(
            f"  n={res['n']}  "
            + "  ".join(f"top-{k}={v:.4f}" for k, v in res["topk"].items())
            + f"  MRR={res['mrr']:.4f}  用时 {res['seconds']:.1f}s（{res['per_decision']:.2f}s/条）",
            flush=True,
        )

    lines = ["# 四臂对照结果", ""]
    lines.append(f"- 数据：`{data_path}`" + (f"（前 {args.limit} 条）" if args.limit else ""))
    lines.append(f"- 模型：`{args.model}`，dtype={args.dtype}")
    lines.append("")
    head = "| 臂 | level | prior | n | " + " | ".join(f"top-{k}" for k in topk) + " | MRR | s/条 |"
    lines.append(head)
    lines.append("|" + "---|" * (6 + len(topk)))
    for r in results:
        cells = [r["arm"], r["level"], r["prior"], str(r["n"])]
        cells += [f"{r['topk'][k]:.4f}" for k in topk]
        cells += [f"{r['mrr']:.4f}", f"{r['per_decision']:.2f}"]
        lines.append("| " + " | ".join(cells) + " |")
    (outdir / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n汇总已写入 {outdir / 'summary.md'}")


if __name__ == "__main__":
    main()
