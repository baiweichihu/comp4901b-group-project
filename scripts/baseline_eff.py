#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B0：牌效启发式基线（向听 → 进张 → 靠外）。

一个样本 = 一个「自由选择」决策点：剔除已立直的点（立直后只能打摸到的那张）
与没有 Mortal 参照的点。当前 dev-3000 上剩下 2800 点。

对每个候选弃牌（**候选集一律取 `sample["legal"]`**，不从 tehai 自己重算，
否则会把食替禁掉的牌算进来）：

1. 打掉后算向听数（普通型 + 七对 + 国士，鸣牌按面字数计入）；
2. 算进张：还能摸到的牌里，哪些能把向听数降下来，按**剩余枚数**加权，
   并列再比**进张种类数**；
3. 排序键 `(向听, -进张枚数, -进张种类, -靠外度)`，靠外度 = 字牌 2 / 幺九 1 / 中张 0；
   仍并列时取牌序最小者，并记录并列组大小（看有多少点其实是并列打哪张都算）。

进张的「剩余枚数」= 4 − 已见张数，已见 = 自家手牌 + 四家牌河 + 四家公开鸣牌 + 宝牌指示牌。
（他家暗杠在样本里 `tiles` 为 null，不算公开信息，这几张扣不到，属已知偏差。）
曾另算过「只扣自家手牌」的口径作对比：48.39%，比扣可见牌低 2.36 点（配对 McNemar
p=5.5e-06）。那个口径不切实际——没人只看自己手牌算牌效——所以不再保留。

赤牌：候选与标签都按牌种比较（`5pr` 记作 `5p`）。B0 不看宝牌价值，
所以「打赤五」与「打普通五」在 B0 眼里没有区别。

用法：
    python scripts/baseline_eff.py                     # 跑全量 2800 点
    python scripts/baseline_eff.py --limit 50          # 先验小批
"""

import argparse
import json
import sys
import time
from functools import lru_cache
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SAMPLES = REPO_ROOT / "data" / "processed" / "dev-3000.jsonl"
DEFAULT_REF = REPO_ROOT / "data" / "processed" / "ref-3000-d.jsonl"
DEFAULT_OUT = REPO_ROOT / "data" / "processed" / "baseline-b0-3000.jsonl"
DEFAULT_SUMMARY = REPO_ROOT / "data" / "processed" / "baseline-b0-summary.json"

TILE_TYPES = (
    [f"{n}m" for n in range(1, 10)]
    + [f"{n}p" for n in range(1, 10)]
    + [f"{n}s" for n in range(1, 10)]
    + ["E", "S", "W", "N", "P", "F", "C"]
)
TILE_INDEX = {t: i for i, t in enumerate(TILE_TYPES)}
YAOCHUU = (0, 8, 9, 17, 18, 26, 27, 28, 29, 30, 31, 32, 33)


def tile_type(pai: str) -> str:
    """去掉赤牌后缀：5mr -> 5m。"""
    return pai[:-1] if pai.endswith("r") else pai


def iso_rank(i: int) -> int:
    """靠外度：字牌 2、幺九 1、中张 0（大者优先打出）。"""
    if i >= 27:
        return 2
    return 1 if i % 9 in (0, 8) else 0


# ---------- 向听数 ----------


def _regular_shanten(cnt, sets: int) -> int:
    """普通型向听：8 - 2*面子 - 搭子，面子+搭子 ≤ 5；无雀头且满 5 组时 +1。

    `sets` 是已成面子数（吃/碰/杠，暗杠与加杠后的那组都算 1 个）。
    """
    work = list(cnt)
    best = 8

    def dfs(i: int, m: int, t: int, pair: bool) -> None:
        nonlocal best
        total_sets = sets + m
        sh = 8 - 2 * total_sets - t
        if total_sets + t == 5 and not pair:
            sh += 1
        if sh < best:
            best = sh
            if best == -1:
                return

        while i < 34 and work[i] == 0:
            i += 1
        if i == 34:
            return
        if total_sets >= 4 and pair:
            return

        c = work[i]

        # 1) 这张牌完全不用（后面任何顺子都从更小的牌起头，所以可以整体丢掉）
        work[i] = 0
        dfs(i + 1, m, t, pair)
        work[i] = c

        # 2) 刻子
        if c >= 3 and m < 4:
            work[i] -= 3
            dfs(i, m + 1, t, pair)
            work[i] += 3

        # 3) 顺子
        if i < 27 and i % 9 <= 6 and m < 4 and work[i + 1] and work[i + 2]:
            work[i] -= 1
            work[i + 1] -= 1
            work[i + 2] -= 1
            dfs(i, m + 1, t, pair)
            work[i] += 1
            work[i + 1] += 1
            work[i + 2] += 1

        # 4) 对子当雀头
        if c >= 2 and not pair:
            work[i] -= 2
            dfs(i, m, t + 1, True)
            work[i] += 2

        # 5) 对子当搭子（例如 1122 里的 11 只作搭子）
        if c >= 2 and total_sets + t < 5:
            work[i] -= 2
            dfs(i, m, t + 1, pair)
            work[i] += 2

        # 6) 两面/边张搭子 (i, i+1)
        if i < 27 and i % 9 <= 7 and work[i + 1] and total_sets + t < 5:
            work[i] -= 1
            work[i + 1] -= 1
            dfs(i, m, t + 1, pair)
            work[i] += 1
            work[i + 1] += 1

        # 7) 嵌张搭子 (i, i+2)
        if i < 27 and i % 9 <= 6 and work[i + 2] and total_sets + t < 5:
            work[i] -= 1
            work[i + 2] -= 1
            dfs(i, m, t + 1, pair)
            work[i] += 1
            work[i + 2] += 1

    dfs(0, 0, 0, False)
    return best


def _chiitoi_shanten(cnt) -> int:
    pairs = sum(1 for x in cnt if x >= 2)
    kinds = sum(1 for x in cnt if x >= 1)
    return 6 - pairs + max(0, 7 - kinds)


def _kokushi_shanten(cnt) -> int:
    distinct = sum(1 for i in YAOCHUU if cnt[i] >= 1)
    has_pair = any(cnt[i] >= 2 for i in YAOCHUU)
    return 13 - distinct - (1 if has_pair else 0)


@lru_cache(maxsize=None)
def shanten(cnt: tuple, sets: int) -> int:
    """最小向听数。`cnt` 为 34 维元组（自家暗手），`sets` 为已成面子数。"""
    best = _regular_shanten(cnt, sets)
    if sets == 0:  # 有鸣牌就不可能七对/国士
        best = min(best, _chiitoi_shanten(cnt), _kokushi_shanten(cnt))
    return best


# ---------- 局面处理 ----------


def counts_from_tiles(tiles) -> list:
    cnt = [0] * 34
    for t in tiles:
        cnt[TILE_INDEX[tile_type(t)]] += 1
    return cnt


def count_melds(melds):
    """返回 (面子数, 暗杠数)。加杠在样本里会与之前的碰各留一条记录，要去重。"""
    n_kakan = sum(1 for m in melds if m["type"] == "kakan")
    n_ankan = sum(1 for m in melds if m["type"] == "ankan")
    return len(melds) - n_kakan, n_ankan


def visible_counts(sample: dict) -> list:
    """场上公开可见的牌：四家牌河 + 四家公开鸣牌 + 宝牌指示牌（自家手牌另行相加）。"""
    vis = [0] * 34
    inp = sample["input"]
    for river in inp["discards"]:
        for t in river:
            vis[TILE_INDEX[tile_type(t)]] += 1
    for seat_melds in inp["melds"]:
        for m in seat_melds:
            if not m.get("tiles"):
                continue  # 他家暗杠不公开
            for t in m["tiles"]:
                vis[TILE_INDEX[tile_type(t)]] += 1
    for t in inp["dora_markers"]:
        vis[TILE_INDEX[tile_type(t)]] += 1
    return vis


def baseline_decision(sample: dict) -> dict:
    seat = sample["input"]["self"]
    tehai = sample["input"]["tehai"]
    melds = sample["input"]["melds"][seat]
    sets, n_ankan = count_melds(melds)

    cnt14 = counts_from_tiles(tehai)
    vis = visible_counts(sample)

    # 自检：暗手张数应当等于 14 - 3*面子。暗杠时手上少 4 张但多摸一张岭上，正好抵掉，
    # 所以这条对暗杠同样成立（杠出来的第 4 张不计入 14 张的账）
    expect = 14 - 3 * sets
    if len(tehai) != expect:
        print(f"⚠️ 手牌张数异常：{sample['game_id']} 第 {sample['kyoku_index']} 局 "
              f"{len(tehai)} 张（预期 {expect}，面子 {sets}，暗杠 {n_ankan}）", file=sys.stderr)

    cands = []
    for t in sample["legal"]:
        i = TILE_INDEX[t]
        if cnt14[i] <= 0:
            print(f"⚠️ 候选 {t} 不在手牌里：{sample['game_id']}", file=sys.stderr)
            continue
        cnt13 = list(cnt14)
        cnt13[i] -= 1
        s = shanten(tuple(cnt13), sets)
        cands.append({"t": t, "i": i, "s": s, "cnt13": cnt13})

    best_s = min(c["s"] for c in cands)

    # 进张只对「最小向听」那一组算——其余候选按排序键不可能胜出
    for c in cands:
        c["u"] = c["k"] = None
    for c in cands:
        if c["s"] != best_s:
            continue
        u = k = 0
        base = c["cnt13"]
        for j in range(34):
            rem = 4 - base[j] - vis[j]   # 自家手牌（base）+ 场上公开信息（vis）
            if rem <= 0:
                continue
            nxt = list(base)
            nxt[j] += 1
            if shanten(tuple(nxt), sets) >= best_s:
                continue
            k += 1
            u += rem
        c["u"], c["k"] = u, k

    # 非最小向听的候选没算进张（按排序键不可能胜出），用 -1 占位保证可比
    def key(c):
        u = -1 if c["u"] is None else c["u"]
        k = -1 if c["k"] is None else c["k"]
        return (c["s"], -u, -k, -iso_rank(c["i"]), c["i"])

    top = min(cands, key=key)

    # 并列组：与第一名在 (向听, -枚数, -种类) 上相同的候选个数
    tie = sum(
        1 for c in cands if (c["s"], c["u"], c["k"]) == (top["s"], top["u"], top["k"])
    )

    return {
        "game_id": sample["game_id"],
        "kyoku_index": sample["kyoku_index"],
        "seat": seat,
        "disc_seq": sample["meta"]["disc_seq"],
        "label": sample["label"],
        "n_legal": sample["meta"]["n_legal"],
        "sets": sets,
        "b0": {
            "discard": top["t"],
            "shanten": top["s"],
            "ukeire": top["u"],
            "kinds": top["k"],
            "tie_group": tie,
        },
        "cands": [
            {"t": c["t"], "s": c["s"], "u": c["u"], "k": c["k"]} for c in cands
        ],
    }


def evaluate(sample: dict, ref: dict) -> dict:
    row = baseline_decision(sample)
    mortal = ref["probs"]
    mortal_top = max(range(34), key=lambda i: mortal[i])
    row["mortal_top"] = TILE_TYPES[mortal_top]
    row["mortal_top_prob"] = round(float(mortal[mortal_top]), 6)
    return row


# ---------- 装载与汇总 ----------


def load_ref(path: Path) -> dict:
    ref = {}
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            ref[(r["game_id"], r["kyoku_index"], r["seat"], r["turn"])] = r
    return ref


def pct(a: int, b: int) -> str:
    return f"{100.0 * a / b:6.2f}%" if b else "   n/a"


def main() -> None:
    ap = argparse.ArgumentParser(description="B0 牌效启发式基线")
    ap.add_argument("--samples", default=str(DEFAULT_SAMPLES))
    ap.add_argument("--ref", default=str(DEFAULT_REF))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--summary", default=str(DEFAULT_SUMMARY))
    ap.add_argument("--limit", type=int, default=0, help="只跑前 N 个可用点（试跑用）")
    args = ap.parse_args()

    ref = load_ref(Path(args.ref))
    samples = []
    n_riichi = n_noref = 0
    with open(args.samples, encoding="utf-8") as fh:
        for line in fh:
            s = json.loads(line)
            me = s["input"]["self"]
            if s["input"]["reach"][me]:
                n_riichi += 1
                continue
            if (s["game_id"], s["kyoku_index"], me, s["meta"]["disc_seq"]) not in ref:
                n_noref += 1
                continue
            samples.append(s)
    if args.limit:
        samples = samples[: args.limit]

    print(f"样本 {len(samples)} 点（剔除立直 {n_riichi}、无参照 {n_noref}）")
    print(f"向听缓存起步中…… 前 3 点的候选数：", end="", flush=True)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    started = time.time()
    for k, s in enumerate(samples):
        r = ref[(s["game_id"], s["kyoku_index"], s["input"]["self"], s["meta"]["disc_seq"])]
        rows.append(evaluate(s, r))
        if k < 3:
            print(f"{len(rows[-1]['cands'])} ", end="", flush=True)
        if (k + 1) % 200 == 0:
            el = time.time() - started
            print(f"\n  {k + 1}/{len(samples)} 点，{el:.1f}s（{el / (k + 1) * 1000:.0f} ms/点）", flush=True)
    print()

    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    # ---------- 汇总 ----------
    n = len(rows)
    stats = {
        "n_points": n,
        "vs_mortal": 0,
        "vs_label": 0,
        "label_vs_mortal": 0,
        "tie_points": 0,          # 最优组 >1（靠外规则真正起了作用）
        "random_expect": 0.0,
        "by_n_legal": {},
    }
    for row in rows:
        b0 = row["b0"]["discard"]
        mortal = row["mortal_top"]
        label = tile_type(row["label"])
        if b0 == mortal:
            stats["vs_mortal"] += 1
        if b0 == label:
            stats["vs_label"] += 1
        if label == mortal:
            stats["label_vs_mortal"] += 1
        if row["b0"]["tie_group"] > 1:
            stats["tie_points"] += 1
        stats["random_expect"] += 1.0 / row["n_legal"]

        bucket = row["n_legal"]
        b = stats["by_n_legal"].setdefault(bucket, {"n": 0, "mortal": 0, "label": 0})
        b["n"] += 1
        if b0 == mortal:
            b["mortal"] += 1
        if b0 == label:
            b["label"] += 1

    stats["random_expect"] /= n if n else 1
    out_summary = {
        "n_points": n,
        "vs_mortal_top1": stats["vs_mortal"] / n,
        "vs_human_label_top1": stats["vs_label"] / n,
        "human_label_vs_mortal_top1": stats["label_vs_mortal"] / n,
        "tie_ratio": stats["tie_points"] / n,
        "uniform_legal_expect": stats["random_expect"],
        "by_n_legal": {
            str(k): {"n": v["n"], "vs_mortal": v["mortal"] / v["n"], "vs_label": v["label"] / v["n"]}
            for k, v in sorted(stats["by_n_legal"].items())
        },
    }
    Path(args.summary).write_text(
        json.dumps(out_summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    print("\n=== B0 牌效基线（与第 1 节同一张表的行） ===")
    print(f"点数：{n}")
    print(f"B0 vs Mortal top-1：{pct(stats['vs_mortal'], n)}")
    print(f"B0 vs 人类 label ：{pct(stats['vs_label'], n)}")
    print()
    print("—— 同口径自检 ——")
    print(f"人类 label vs Mortal top-1：{pct(stats['label_vs_mortal'], n)}（HANDOVER 记 75.93%）")
    print(f"随机（逐点 1/候选数）期望 ：{stats['random_expect'] * 100:6.2f}%"
          f"（1/平均候选数 为 {100.0 / (sum(r['n_legal'] for r in rows) / n):.2f}%）")
    print()
    print(f"并列点数（最优组 >1，靠外规则起作用）：{stats['tie_points']} / {n}"
          f" = {100.0 * stats['tie_points'] / n:.2f}%")
    print("\n—— 按合法候选数分层 ——")
    print(f"{'n_legal':>7} {'点数':>5} {'vs Mortal':>10} {'vs 人类':>9}")
    for k, v in sorted(stats["by_n_legal"].items()):
        print(f"{k:>7} {v['n']:>5} {pct(v['mortal'], v['n']):>10} {pct(v['label'], v['n']):>9}")

    print(f"\n写出：{out_path}（{out_path.stat().st_size / 1e6:.1f} MB）")
    print(f"汇总：{args.summary}")
    print(f"耗时：{time.time() - started:.1f}s")

    # 干净收尾：缓存可能占若干 MB
    shanten.cache_clear()


if __name__ == "__main__":
    main()
