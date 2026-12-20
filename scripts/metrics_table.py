#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""指标表：top-1/3/5、MRR、JSD（分布距离）、按 n_legal 分层。

输入全部是本地产物，不需要 GPU：
- `data/processed/merged-3000.jsonl`：交付文件（标签 + 合法集 + Mortal 分布 + Qwen 两臂分布）
- `data/processed/baseline-b0-3000.jsonl`：B0 牌效基线的逐点候选表

统计口径：
- 只取「自由选择」点：`self_riichi == false` 且 `mortal != null`。当前 2800 点。
- 候选集一律用样本里的 `legal`（已扣食替），所有排序都在这个集合内进行。
- 参照有两个：**Mortal 的首选**（`probs34` 在合法集内的 argmax）与**人类实际弃牌**（按牌种，`5pr` 记作 `5p`）。
- top-k：参照牌是否落在该臂排序的前 k 名。MRR：参照牌排名的倒数均值。
- JSD 以 2 为底（取值 0–1），两侧分布都在合法集内重新归一化后比较。
  **只有分布型臂（Qwen 两臂）能算 JSD**；B0 与人类是单点预测，JSD 记作 —。
- 随机基线用解析值：每个点上从 n 个合法牌里均匀随机，
  top-1 期望 `1/n`、top-k 期望 `min(k,n)/n`、MRR 期望 `H_n / n`，再对点取平均。
- B0 的完整排序用它的打分键 `(向听, -进张枚数, -进张种类, -靠外度, 牌序)` 重建；
  脚本会断言重建出的第 1 名等于 `baseline-b0-3000.jsonl` 里存的 `b0.discard`。

用法：
    python scripts/metrics_table.py
"""

import argparse
import json
import math
import random
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MERGED = REPO_ROOT / "data" / "processed" / "merged-3000.jsonl"
BASELINE = REPO_ROOT / "data" / "processed" / "baseline-b0-3000.jsonl"
OUT_JSON = REPO_ROOT / "data" / "processed" / "metrics-3000.json"

TILE_TYPES = (
    [f"{n}m" for n in range(1, 10)]
    + [f"{n}p" for n in range(1, 10)]
    + [f"{n}s" for n in range(1, 10)]
    + ["E", "S", "W", "N", "P", "F", "C"]
)
TILE_INDEX = {t: i for i, t in enumerate(TILE_TYPES)}
KS = (1, 3, 5)


def tile_type(pai: str) -> str:
    return pai[:-1] if pai.endswith("r") else pai


def iso_rank(i: int) -> int:
    if i >= 27:
        return 2
    return 1 if i % 9 in (0, 8) else 0


# ---------- 排序与距离 ----------


def rank_of(order, target: str):
    """`order` 是牌种名序列（已按优劣排好），返回 target 的名次（1 起）。"""
    for r, t in enumerate(order, 1):
        if t == target:
            return r
    return None


def prob_order(legal, dist: dict):
    """按概率降序排；同概率按牌序（保证确定性）。"""
    return sorted(legal, key=lambda t: (-dist.get(t, 0.0), TILE_INDEX[t]))


def b0_order(cands: list):
    """用 B0 的打分键重建完整排序（与 baseline_eff.py 的 key 一致）。"""
    def key(c):
        u = -1 if c["u"] is None else c["u"]
        k = -1 if c["k"] is None else c["k"]
        return (c["s"], -u, -k, -iso_rank(TILE_INDEX[c["t"]]), TILE_INDEX[c["t"]])

    return [c["t"] for c in sorted(cands, key=key)]


def jsd_bits(p: dict, q: dict) -> float:
    """Jensen-Shannon 散度（底 2）。两侧都应是已归一化的「牌种 -> 概率」。"""
    keys = set(p) | set(q)
    m = {k: 0.5 * (p.get(k, 0.0) + q.get(k, 0.0)) for k in keys}

    def kl(a, b):
        s = 0.0
        for k, v in a.items():
            if v > 0.0:
                s += v * math.log2(v / b[k])
        return s

    return 0.5 * kl(p, m) + 0.5 * kl(q, m)


def normalized(legal, dist: dict) -> dict:
    s = sum(dist.get(t, 0.0) for t in legal)
    if s <= 0:
        return {t: 1.0 / len(legal) for t in legal}
    return {t: dist.get(t, 0.0) / s for t in legal}


# ---------- 单臂统计 ----------


class Arm:
    def __init__(self, name: str, kind: str):
        self.name = name
        self.kind = kind          # "dist" = 有分布（可算 JSD）；"point" = 单点
        self.n = 0
        self.hits = {f"mortal_top{k}": 0 for k in KS}
        self.hits.update({f"label_top{k}": 0 for k in KS})
        self.rr_mortal = 0.0
        self.rr_label = 0.0
        self.jsd_sum = 0.0
        self.jsd_vals = []
        self.by_bucket = {}
        self.label_by_game = {}

    def bucket(self, b: str):
        return self.by_bucket.setdefault(
            b, {"n": 0, "mortal_top1": 0, "mortal_top3": 0, "label_top1": 0}
        )


BUCKETS = ("2–7", "8–9", "10–11", "12–13", "14")


def bucket_name(n: int) -> str:
    if n <= 7:
        return "2–7"
    if n <= 9:
        return "8–9"
    if n <= 11:
        return "10–11"
    if n <= 13:
        return "12–13"
    return "14"


def add_point(arm: Arm, game_id, legal, order, mortal_top, label, mortal_dist, arm_dist):
    arm.n += 1
    r_m = rank_of(order, mortal_top)
    r_l = rank_of(order, label)
    if r_m is not None:
        for k in KS:
            if r_m <= k:
                arm.hits[f"mortal_top{k}"] += 1
        arm.rr_mortal += 1.0 / r_m
    if r_l is not None:
        for k in KS:
            if r_l <= k:
                arm.hits[f"label_top{k}"] += 1
        arm.rr_label += 1.0 / r_l
    if arm.kind == "dist":
        d = jsd_bits(mortal_dist, arm_dist)
        arm.jsd_sum += d
        arm.jsd_vals.append(d)

    game_stats = arm.label_by_game.setdefault(game_id, [0, 0])
    game_stats[0] += int(r_l == 1)
    game_stats[1] += 1

    b = arm.bucket(bucket_name(len(legal)))
    b["n"] += 1
    if r_m == 1:
        b["mortal_top1"] += 1
    if r_m is not None and r_m <= 3:
        b["mortal_top3"] += 1
    if r_l == 1:
        b["label_top1"] += 1


def fmt(num: float, den: float) -> float:
    return num / den if den else float("nan")


def percentile(values, p: float) -> float:
    ordered = sorted(values)
    if not ordered:
        return float("nan")
    position = (len(ordered) - 1) * p
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def bootstrap_label_ci(arm: Arm, rng: random.Random, resamples: int):
    games = list(arm.label_by_game)
    values = []
    for _ in range(resamples):
        correct = 0
        points = 0
        for _ in games:
            game_correct, game_points = arm.label_by_game[rng.choice(games)]
            correct += game_correct
            points += game_points
        values.append(correct / points if points else float("nan"))
    return [percentile(values, 0.025), percentile(values, 0.975)]


def bootstrap_delta_ci(model: Arm, baseline: Arm, rng: random.Random, resamples: int):
    games = sorted(set(model.label_by_game) & set(baseline.label_by_game))
    values = []
    for _ in range(resamples):
        delta = 0
        points = 0
        for _ in games:
            game_id = rng.choice(games)
            model_correct, model_points = model.label_by_game[game_id]
            base_correct, base_points = baseline.label_by_game[game_id]
            if model_points != base_points:
                raise ValueError(f"不同臂的游戏点数不一致：{game_id}")
            delta += model_correct - base_correct
            points += model_points
        values.append(delta / points if points else float("nan"))
    return [percentile(values, 0.025), percentile(values, 0.975)]


def main() -> None:
    ap = argparse.ArgumentParser(description="指标表")
    ap.add_argument("--merged", default=str(MERGED))
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--out-json", default=str(OUT_JSON))
    ap.add_argument(
        "--arm",
        action="append",
        default=[],
        help="额外分布型臂：NAME=JSONL。文件必须与 merged 的行序一一对应"
        "（`bench_arms.py` / `anyjev_readout.py` 的输出都满足）",
    )
    ap.add_argument("--bootstrap-resamples", type=int, default=2000)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    if args.bootstrap_resamples <= 0:
        ap.error("--bootstrap-resamples must be positive")

    extra = {}
    for spec in args.arm:
        name, _, path = spec.partition("=")
        if not path:
            raise SystemExit(f"--arm 要写成 NAME=PATH：{spec}")
        rows = [json.loads(x) for x in Path(path).open(encoding="utf-8")]
        extra[name] = rows
        print(f"额外臂 {name}：{len(rows)} 行（{path}）")

    # B0 逐点结果，按主键索引
    base = {}
    with Path(args.baseline).open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            base[(r["game_id"], r["kyoku_index"], r["seat"], r["disc_seq"])] = r

    arms = {
        "b0": Arm("牌效 B0", "point"),
        "raw": Arm("Qwen raw", "dist"),
        "l0none": Arm("Qwen L0（不除先验）", "dist"),
    }
    for name in extra:
        arms[name] = Arm(name, "dist")
    dist_names = ["l0none", "raw"] + list(extra)
    rnd = {"n": 0, "top": {k: 0.0 for k in KS}, "rr": 0.0, "by_bucket": {}}
    human = Arm("人类实际弃牌", "point")   # 参照自己，用于给刻度（只有 top-1 = 100%）

    n_points = 0
    skipped_riichi = skipped_nomortal = 0
    with Path(args.merged).open(encoding="utf-8") as fh:
        for idx, line in enumerate(fh):
            rec = json.loads(line)
            if rec["self_riichi"]:
                skipped_riichi += 1
                continue
            if rec["mortal"] is None:
                skipped_nomortal += 1
                continue

            legal = rec["legal"]
            n = len(legal)
            label = tile_type(rec["label"])
            probs34 = rec["mortal"]["probs34"]
            mortal_dist = normalized(legal, {TILE_TYPES[i]: p for i, p in enumerate(probs34) if p})
            mortal_top = max(legal, key=lambda t: (mortal_dist.get(t, 0.0), -TILE_INDEX[t]))

            key = (rec["game_id"], rec["kyoku_index"], rec["seat"], rec["disc_seq"])
            b0rec = base.get(key)
            if b0rec is None:
                raise SystemExit(f"B0 结果缺这个点：{key}")
            b0order = b0_order(b0rec["cands"])
            assert b0order[0] == b0rec["b0"]["discard"], f"B0 排序重建不一致：{key}"

            add_point(arms["b0"], rec["game_id"], legal, b0order, mortal_top, label, mortal_dist, None)

            for name in dist_names:
                if name in extra:
                    raw_dist = extra[name][idx]["distribution"]
                else:
                    raw_dist = rec["qwen"][name]
                dist = normalized(legal, raw_dist)
                add_point(
                    arms[name], rec["game_id"], legal, prob_order(legal, dist), mortal_top, label, mortal_dist, dist
                )

            # 随机基线的解析期望
            rnd["n"] += 1
            for k in KS:
                rnd["top"][k] += min(k, n) / n
            rnd["rr"] += sum(1.0 / i for i in range(1, n + 1)) / n
            bn = bucket_name(n)
            rb = rnd["by_bucket"].setdefault(bn, {"n": 0, "top": {kk: 0.0 for kk in KS}})
            rb["n"] += 1
            for k in KS:
                rb["top"][k] += min(k, n) / n

            human.n += 1
            human.hits["label_top1"] += 1
            human.hits["mortal_top1"] += int(label == mortal_top)
            n_points += 1

    print(f"点数 {n_points}（剔除立直 {skipped_riichi}、无参照 {skipped_nomortal}）\n")

    # ---------- 表 1：参照 = Mortal ----------
    print("### 参照 = Mortal 首选\n")
    print("| 臂 | top-1 | top-3 | top-5 | MRR | JSD(bit) |")
    print("|---|---|---|---|---|---|")
    rows_json = {}
    for name in ["b0"] + dist_names:
        a = arms[name]
        jsd = f"{a.jsd_sum / len(a.jsd_vals):.4f}" if a.jsd_vals else "—"
        print(
            f"| {a.name} | {100 * fmt(a.hits['mortal_top1'], a.n):.2f}% "
            f"| {100 * fmt(a.hits['mortal_top3'], a.n):.2f}% "
            f"| {100 * fmt(a.hits['mortal_top5'], a.n):.2f}% "
            f"| {fmt(a.rr_mortal, a.n):.4f} | {jsd} |"
        )
        rows_json[name] = {
            "top1": fmt(a.hits["mortal_top1"], a.n),
            "top3": fmt(a.hits["mortal_top3"], a.n),
            "top5": fmt(a.hits["mortal_top5"], a.n),
            "mrr": fmt(a.rr_mortal, a.n),
            "jsd_bits": (sum(a.jsd_vals) / len(a.jsd_vals)) if a.jsd_vals else None,
        }
    print(
        f"| 随机（解析） | {100 * fmt(rnd['top'][1], rnd['n']):.2f}% "
        f"| {100 * fmt(rnd['top'][3], rnd['n']):.2f}% "
        f"| {100 * fmt(rnd['top'][5], rnd['n']):.2f}% "
        f"| {fmt(rnd['rr'], rnd['n']):.4f} | — |"
    )
    print(f"| 人类实际弃牌 | {100 * fmt(human.hits['mortal_top1'], human.n):.2f}% | — | — | — | — |")

    # ---------- 表 2：参照 = 人类 ----------
    print("\n### 参照 = 人类实际弃牌\n")
    print("| 臂 | top-1 | top-3 | top-5 | MRR |")
    print("|---|---|---|---|---|")
    for name in ["b0"] + dist_names:
        a = arms[name]
        print(
            f"| {a.name} | {100 * fmt(a.hits['label_top1'], a.n):.2f}% "
            f"| {100 * fmt(a.hits['label_top3'], a.n):.2f}% "
            f"| {100 * fmt(a.hits['label_top5'], a.n):.2f}% "
            f"| {fmt(a.rr_label, a.n):.4f} |"
        )
        rows_json[name].update(
            {
                "label_top1": fmt(a.hits["label_top1"], a.n),
                "label_top3": fmt(a.hits["label_top3"], a.n),
                "label_top5": fmt(a.hits["label_top5"], a.n),
                "label_mrr": fmt(a.rr_label, a.n),
            }
        )
    print(
        f"| 随机（解析） | {100 * fmt(rnd['top'][1], rnd['n']):.2f}% "
        f"| {100 * fmt(rnd['top'][3], rnd['n']):.2f}% "
        f"| {100 * fmt(rnd['top'][5], rnd['n']):.2f}% "
        f"| {fmt(rnd['rr'], rnd['n']):.4f} |"
    )

    # ---------- 表 3：按 n_legal 分层（参照 = Mortal）----------
    buckets = [b for b in BUCKETS if any(b in a.by_bucket for a in arms.values())]
    print("\n### 按合法候选数分层（参照 = Mortal）\n")
    print("| n_legal | 点数 | B0 top-1 | B0 top-3 | raw top-1 | L0 top-1 | 随机 top-1 |")
    print("|---|---|---|---|---|---|---|")
    layer_json = {}
    for bn in buckets:
        nb = arms["b0"].by_bucket.get(bn, {"n": 0, "mortal_top1": 0, "mortal_top3": 0})
        nr = arms["raw"].by_bucket.get(bn, {"n": 0, "mortal_top1": 0})
        nl = arms["l0none"].by_bucket.get(bn, {"n": 0, "mortal_top1": 0})
        rr = rnd["by_bucket"].get(bn, {"n": 0, "top": {k: 0.0 for k in KS}})
        print(
            f"| {bn} | {nb['n']} "
            f"| {100 * fmt(nb['mortal_top1'], nb['n']):.2f}% "
            f"| {100 * fmt(nb['mortal_top3'], nb['n']):.2f}% "
            f"| {100 * fmt(nr['mortal_top1'], nr['n']):.2f}% "
            f"| {100 * fmt(nl['mortal_top1'], nl['n']):.2f}% "
            f"| {100 * fmt(rr['top'][1], rr['n']):.2f}% |"
        )
        layer_json[bn] = {
            "n": nb["n"],
            "b0_top1": fmt(nb["mortal_top1"], nb["n"]),
            "b0_top3": fmt(nb["mortal_top3"], nb["n"]),
            "raw_top1": fmt(nr["mortal_top1"], nr["n"]),
            "l0none_top1": fmt(nl["mortal_top1"], nl["n"]),
            "random_top1": fmt(rr["top"][1], rr["n"]),
        }

    # JSD 的分布形态比均值更能说明问题，附带中位数与四分位
    for name in dist_names:
        v = sorted(arms[name].jsd_vals)
        if not v:
            continue
        q = lambda p: v[min(len(v) - 1, int(p * len(v)))]
        print(
            f"\n{arms[name].name} 的 JSD 分布：均值 {sum(v) / len(v):.4f} "
            f"中位数 {q(0.5):.4f} p10 {q(0.10):.4f} p90 {q(0.90):.4f}"
        )

    bootstrap = {}
    rng = random.Random(args.seed)
    for name in ["b0"] + dist_names:
        arm = arms[name]
        ci = bootstrap_label_ci(arm, rng, args.bootstrap_resamples)
        bootstrap[name] = {
            "games": len(arm.label_by_game),
            "resamples": args.bootstrap_resamples,
            "seed": args.seed,
            "label_top1_ci95": ci,
        }
        if name != "b0":
            bootstrap[name]["label_top1_delta_vs_b0_ci95"] = bootstrap_delta_ci(
                arm, arms["b0"], rng, args.bootstrap_resamples
            )

    print("\n### 按对局聚类 bootstrap（人类 top-1）\n")
    print("| 臂 | 95% CI | 相对 B0 的差值 95% CI |")
    print("|---|---|---|")
    for name in ["b0"] + dist_names:
        entry = bootstrap[name]
        delta = entry.get("label_top1_delta_vs_b0_ci95")
        delta_text = "—" if delta is None else f"[{delta[0]:.4f}, {delta[1]:.4f}]"
        print(
            f"| {arms[name].name} | [{entry['label_top1_ci95'][0]:.4f}, "
            f"{entry['label_top1_ci95'][1]:.4f}] | {delta_text} |"
        )

    out = {
        "n_points": n_points,
        "excluded": {"self_riichi": skipped_riichi, "no_mortal_ref": skipped_nomortal},
        "arms": rows_json,
        "random_analytic": {
            "top1": fmt(rnd["top"][1], rnd["n"]),
            "top3": fmt(rnd["top"][3], rnd["n"]),
            "top5": fmt(rnd["top"][5], rnd["n"]),
            "mrr": fmt(rnd["rr"], rnd["n"]),
        },
        "by_n_legal": layer_json,
        "game_cluster_bootstrap": bootstrap,
    }
    Path(args.out_json).write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\n写出：{args.out_json}")


if __name__ == "__main__":
    main()
