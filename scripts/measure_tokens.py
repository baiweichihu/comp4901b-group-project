#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""量 token 长度：把决策点渲染成 AnyJev 的真实 prompt，用 Qwen 的 tokenizer 数 token。

为什么需要它：`docs/model-and-training.md` 的 D7「不做序列长度处理」是按「状态是百 token 量级」
这个预期定的，从没实测过。训练前的配置（batch 大小、要不要截断）都依赖这个数。

做法：
- 状态文本与问题文本 **直接复用 `anyjev_readout.py` 的 `build_state` / `QUESTION`**（单一来源，避免漂移）；
- prompt 用 AnyJev 自己的 `anyjev.readout.build_prompt` + `_render` 渲染，
  所以量到的就是实际推理/训练会看到的那个字符串，包括 system 与 chat template 的包裹；
- 用 Qwen 的 tokenizer 数 token 数。

必须在装了 anyjev + transformers 的环境里跑（集群），本机没有这些依赖。

用法（集群）：
    HF_HOME=/homes/lliel/hf TMPDIR=/homes/lliel/tmp HF_HUB_DISABLE_XET=1 \
        /homes/lliel/jev/bin/python scripts/measure_tokens.py \
        --data /homes/lliel/mahjong/data/processed/dev-3000.jsonl --limit 500
"""

import argparse
import gzip
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anyjev_readout import QUESTION, build_state  # noqa: E402  单一来源

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = REPO_ROOT / "data" / "processed" / "dev-3000.jsonl"


def percentiles(values, ps=(0.5, 0.9, 0.99)):
    v = sorted(values)
    n = len(v)
    return {f"p{int(p * 100)}": v[min(n - 1, int(p * n))] for p in ps}


def main() -> None:
    ap = argparse.ArgumentParser(description="量 AnyJev prompt 的 token 长度")
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--limit", type=int, default=500, help="最多量多少个样本（0 = 全部）")
    ap.add_argument("--model", default="Qwen/Qwen3-4B", help="tokenizer 来源（用本地缓存时保持 HF id）")
    ap.add_argument("--offline", action="store_true", default=True, help="只用本地缓存（默认开）")
    ap.add_argument("--out", default="", help="逐样本长度的 JSONL（可选）")
    args = ap.parse_args()

    try:
        from anyjev import Question
        from anyjev.readout import DEFAULT_SYSTEM, _render, answer_labels, build_prompt
        from transformers import AutoTokenizer
    except ImportError as exc:  # pragma: no cover
        sys.exit(f"缺依赖（要在集群的 venv 里跑）：{exc}")

    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=args.offline)
    print(f"tokenizer：{args.model}（chat_template {'有' if tokenizer.chat_template else '无'}）")
    print(f"system prompt 长度：{len(DEFAULT_SYSTEM)} 字符")

    data_path = Path(args.data)
    if not data_path.exists():
        sys.exit(f"数据不存在：{data_path}")
    opener = gzip.open if data_path.suffix == ".gz" else open

    rows = []
    with opener(data_path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if args.limit and len(rows) >= args.limit:
                break
            sample = json.loads(line)
            state_text = build_state(sample)
            q = Question.choice(QUESTION, sample["legal"], name="discard")
            spec = build_prompt(
                state_text,
                q,
                list(range(len(q.options))),
                system=DEFAULT_SYSTEM,
                labels=answer_labels(q),
            )
            prompt = _render(tokenizer, spec.system, spec.user)

            n_prompt = len(tokenizer(prompt, add_special_tokens=False)["input_ids"])
            n_state = len(tokenizer(state_text, add_special_tokens=False)["input_ids"])
            n_system = len(tokenizer(spec.system, add_special_tokens=False)["input_ids"])
            # spec.split 之后是「选项 + 作答指令」这一块，同一状态内各排列共享
            n_tail = n_prompt - len(
                tokenizer(spec.user[: spec.split], add_special_tokens=False)["input_ids"]
            ) - n_system

            # 目标答案：单个字母（训练时监督的 token 数）
            labels = answer_labels(q)
            label = sample["label"]
            label_type = label[:-1] if label.endswith("r") else label
            want = labels[q.options.index(label_type)] if label_type in q.options else None
            n_answer = (
                len(tokenizer(want, add_special_tokens=False)["input_ids"]) if want else None
            )

            rows.append(
                {
                    "n_prompt": n_prompt,
                    "n_state": n_state,
                    "n_system": n_system,
                    "n_tail": n_tail,
                    "n_options": len(q.options),
                    "n_answer": n_answer,
                    "disc_seq": sample["meta"].get("disc_seq"),
                }
            )

    if not rows:
        sys.exit("没有样本")

    n = len(rows)
    prompt = [r["n_prompt"] for r in rows]
    print(f"\n样本 {n} 个")
    print(f"完整 prompt token 数：中位 {sorted(prompt)[n // 2]}  {percentiles(prompt)}  "
          f"min {min(prompt)}  max {max(prompt)}")
    for field, name in (
        ("n_state", "状态 JSON"),
        ("n_system", "system"),
        ("n_tail", "选项+作答指令"),
    ):
        vals = [r[field] for r in rows]
        print(f"  {name:10s} 中位 {sorted(vals)[n // 2]:4d}  max {max(vals):4d}")
    ans = [r["n_answer"] for r in rows if r["n_answer"] is not None]
    if ans:
        print(f"  答案字母   {'单 token' if set(ans) == {1} else f'非单 token：{sorted(set(ans))}'}")

    # 训练侧的粗估：按最长样本不截断（D7 的成立条件）
    print(f"\n不截断所需 max_length ≈ {max(prompt)}；超出 4096 的样本数："
          f"{sum(1 for x in prompt if x > 4096)}")

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("w", encoding="utf-8", newline="\n") as fo:
            for r in rows:
                fo.write(json.dumps(r, ensure_ascii=False) + "\n")
        print(f"逐样本长度写出：{out}")


if __name__ == "__main__":
    main()
