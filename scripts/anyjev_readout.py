#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""读取层：把一个决策点样本喂给 AnyJev，拿回候选弃牌的概率分布。

输入：`scripts/extract_decision_points.py` 产出的 JSONL(.gz) 样本
输出：每个样本一行结果（top-1、概率分布、是否命中标签），可选算指标

用法：
    # 本地空跑（不需要 GPU、不需要装 anyjev）：用假后端验证管线与指标
    python scripts/anyjev_readout.py --data data/processed/dev-5000.jsonl.gz --limit 200 --backend mock

    # 真跑（需要 GPU 与 pip install "anyjev[hf]"）
    python scripts/anyjev_readout.py --data data/processed/dev-5000.jsonl.gz --limit 500 \
        --backend anyjev --model Qwen/Qwen3-4B --level L0 --out data/processed/readout-dev500.jsonl

约定与依据：
- 状态编码沿用已定口径 = **结构化 JSON**（`docs/decision-scope.md` D10）：样本里 `input` 字段
  直接序列化进 prompt，不做另一套自然语言改写。
- 选项集 = 该决策点的合法弃牌牌种（`legal` 字段），顺序固定，因此字母 A/B/C… 的分配也是确定的。
- 选项上限 26（AnyJev 的 letter readout 限制，见 `docs/limitations.md`）；弃牌候选最多 14 项，够用。
- 标签里的赤五（`5mr`）按牌种比对本（`5mr` 与 `5m` 同属 `5m`）。
- `L0` 模式下单个决策点要跑 K 次 prefill（K = 选项数），成本按这个口径估。
"""

import argparse
import gzip
import json
import math
import random
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

INSTRUCTION = (
    "You are playing Japanese riichi mahjong. "
    "The current state is given as JSON. "
    "Decide which tile to discard from your hand. "
    "Answer with the option letter of that tile."
)

SCHEMA_NOTE = (
    "Field notes: self = your seat (0-3); jikaze/bakaze = your seat wind / round wind; "
    "tehai = your own hand tiles; melds/discards = public melds and discards of all four seats "
    "(tiles null means a concealed kan whose tiles are hidden); dora_markers = dora indicator tiles; "
    "reach = whether each seat has declared riichi; turn = how many tiles you have discarded so far."
)


def tile_type(pai: str) -> str:
    return pai[:-1] if pai.endswith("r") else pai


def build_state(sample: dict) -> str:
    """把样本的 input 字段渲染成 prompt 的状态部分（结构化 JSON，不另造一套说法）。"""
    state_json = json.dumps(sample["input"], ensure_ascii=False, separators=(",", ":"))
    return f"{INSTRUCTION}\n\n{SCHEMA_NOTE}\n\nState:\n{state_json}"


def build_question_text(sample: dict) -> str:
    return "Which tile do you discard? Options are labeled A, B, C, ... in the given order."


# ---------------- 后端 ----------------


class MockReadout:
    """假后端：不装 anyjev、不用 GPU，用来验证管线与指标代码本身没有写错。"""

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def distribution(self, sample: dict):
        legal = sample["legal"]
        weights = [max(self.rng.random(), 1e-6) ** 2 for _ in legal]
        total = sum(weights)
        return {t: w / total for t, w in zip(legal, weights)}, "mock"


class AnyJevReadout:
    """真后端：需要 pip install "anyjev[hf]" 与一块 GPU（本机没有）。"""

    def __init__(self, model: str, level: str = "L0", engine: str = "transformers"):
        try:
            from anyjev import Decider, Question
        except ImportError:  # pragma: no cover
            sys.exit('缺少 anyjev：pip install "anyjev[hf]"')
        self._Question = Question
        self.level = level
        if engine != "transformers":
            sys.exit(f"暂未接入的 engine：{engine}")

        from anyjev.backends.hf import HFBackend

        self.decider = Decider(HFBackend(model), level=level)
        # AnyJev 是 pre-alpha，签名可能变；等级不对就直接停，别拿错等级的数字当结果
        if getattr(self.decider, "level", level) != level:
            sys.exit(
                f"Decider 的等级与请求不符：请求 {level}，实得 {getattr(self.decider, 'level', None)}"
            )

    def distribution(self, sample: dict):
        q = self._Question.choice(build_question_text(sample), sample["legal"], name="discard")
        result = self.decider.decide(build_state(sample), [q])["discard"]
        if result.level != self.level:
            sys.exit(f"返回等级与请求不符：请求 {self.level}，实得 {result.level}")
        return dict(result.distribution), result.level


# ---------------- 指标 ----------------


def rank_of(label: str, distribution: dict) -> int:
    """标签在分布里的名次（1 = 第一）。"""
    want = tile_type(label)
    ordered = sorted(distribution.items(), key=lambda kv: -kv[1])
    for i, (tile, _) in enumerate(ordered, start=1):
        if tile == want:
            return i
    return len(ordered) + 1


def main() -> None:
    parser = argparse.ArgumentParser(description="AnyJev 读取层：状态 -> 候选弃牌分布")
    parser.add_argument("--data", default=str(REPO_ROOT / "data" / "processed" / "dev-5000.jsonl.gz"))
    parser.add_argument("--limit", type=int, default=200, help="最多处理多少个样本")
    parser.add_argument("--backend", choices=["mock", "anyjev"], default="mock")
    parser.add_argument("--model", default="Qwen/Qwen3-4B")
    parser.add_argument("--level", default="L0", choices=["raw", "L0"])
    parser.add_argument("--out", default="", help="结果写到哪里（JSONL，可选）")
    parser.add_argument("--topk", default="1,3,5", help="要报告哪几个 top-k")
    parser.add_argument("--dump-prompt", action="store_true", help="只打印渲染出的状态与选项，不跑模型")
    args = parser.parse_args()

    if args.dump_prompt:
        data_path = Path(args.data)
        opener = gzip.open if data_path.suffix == ".gz" else open
        with opener(data_path, "rt", encoding="utf-8") as fh:
            for i, line in enumerate(fh):
                if i >= 3:
                    break
                sample = json.loads(line)
                print(f"===== sample {i} =====")
                print(build_state(sample))
                print(f"\n[question] {build_question_text(sample)}")
                print(f"[options] {sample['legal']}")
                print(f"[label] {sample['label']}\n")
        return

    if args.backend == "mock":
        readout = MockReadout()
    else:
        readout = AnyJevReadout(args.model, level=args.level)

    topk = [int(x) for x in args.topk.split(",") if x.strip()]

    data_path = Path(args.data)
    if not data_path.exists():
        sys.exit(f"数据文件不存在：{data_path}")
    opener = gzip.open if data_path.suffix == ".gz" else open

    out_fh = None
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        out_fh = open(args.out, "w", encoding="utf-8", newline="\n")

    n = 0
    hits = {k: 0 for k in topk}
    rr_sum = 0.0
    started = time.time()

    with opener(data_path, "rt", encoding="utf-8") as fh:
        for line in fh:
            if n >= args.limit:
                break
            sample = json.loads(line)
            dist, level = readout.distribution(sample)
            label = sample["label"]
            r = rank_of(label, dist)
            n += 1
            for k in topk:
                if r <= k:
                    hits[k] += 1
            rr_sum += 1.0 / r

            if out_fh:
                out_fh.write(
                    json.dumps(
                        {
                            "game_id": sample["game_id"],
                            "kyoku_index": sample["kyoku_index"],
                            "self": sample["input"]["self"],
                            "legal": sample["legal"],
                            "label": label,
                            "rank": r,
                            "level": level,
                            "distribution": dist,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    if out_fh:
        out_fh.close()

    elapsed = time.time() - started
    print(f"后端：{args.backend}   处理样本：{n}   耗时：{elapsed:.1f}s")
    if n == 0:
        return
    for k in topk:
        print(f"top-{k} 命中率：{hits[k] / n:.4f}")
    print(f"MRR：{rr_sum / n:.4f}")
    if args.backend == "mock":
        print("\n注意：mock 后端的数字没有意义，只用于确认管线能跑通。")


if __name__ == "__main__":
    main()
