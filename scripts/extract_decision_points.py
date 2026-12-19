#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 parquet shard 抽取「何切」决策点样本。

一个样本 = 一个打牌决策点：
    输入 = 该时刻能看到的公开信息 + **自家手牌**（对手手牌不进入输入）
    标签 = 实际打出的那张牌
    附带 = 合法动作列表（按牌种去重）与若干元数据

输出每行一个 JSON 样本，写到 data/processed/ 下（默认 gzip）。

用法：
    # 量体积用的探针（200 局）
    python scripts/extract_decision_points.py --only tenhou-00015 --games 200 --out data/processed/probe.jsonl.gz

    # dev 划分：train 侧 source，5000 局
    python scripts/extract_decision_points.py --sources dataset --games 5000 --out data/processed/dev-5000.jsonl.gz

    # 只数样本、不落盘
    python scripts/extract_decision_points.py --only tenhou-00015 --games 100 --no-write

约定：
- 「牌种」= 去掉赤牌 r 后缀后的牌（5mr 与 5m 同属 5m）。合法动作数按牌种去重计数。
- 决策点 = 某人打牌之前的时刻，且其手牌牌种数 > 1（`docs/decision-scope.md` D8）。
- 立直宣言（reach 事件）后即视为已立直；杠后立即摸打的打牌标记为岭上。
- **杠后新宝牌统一按「杠一成立即公开」处理**：M 联赛规则第 4 章第 5 条第 5 项要求
  杠子开示确认时立即显示杠宝牌，第 2 章第 5 条要求明示杠子后才能摸岭上牌，故到打牌时
  新宝牌指示牌已经可见。数据里 `dataset` / `tenhou_new` 把它记在打牌之后（摸→打→dora），
  这里在打牌处向后看一条事件补上，使四个 source 的语义一致。
- **暗杠不算公开信息**：他家的暗杠只暴露「存在一个暗杠」，`tiles` 输出为 `null`；自家暗杠照常给出牌面。
- **食替（喰い替え）禁止**：吃/碰/大明杠之后的下一张弃牌，不能打所鸣之牌（现物食替）；
  两面吃还不能打「另一边」那张（筋食替，如 56s 吃 4s 禁 7s、吃 7s 禁 4s）。嵌张吃只有现物。
  该限制只作用于鸣牌后的那一张，打出后解除。天凤、雀魂、世嘉 MJ 都采用这条规则。
- 若打出的牌不在重放出的手牌里，判定该局重放有误：该局作废并计数，不静默出错。
"""

import argparse
import gzip
import json
import sys
import time
from pathlib import Path

try:
    import pyarrow.parquet as pq
except ImportError:  # pragma: no cover
    sys.exit("需要 pyarrow：pip install pyarrow")

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RAW_DIR = REPO_ROOT / "data" / "raw"
DEFAULT_OUT = REPO_ROOT / "data" / "processed" / "decision-points.jsonl.gz"

COLUMNS = ["game_id", "source", "kyoku_first", "aka_flag", "events"]
BATCH_SIZE = 128
PROGRESS_EVERY = 500

# 牌序：用于把手牌与合法动作排成固定顺序（同一局面永远同一序列化结果）
TILE_TYPES = (
    [f"{n}m" for n in range(1, 10)]
    + [f"{n}p" for n in range(1, 10)]
    + [f"{n}s" for n in range(1, 10)]
    + ["E", "S", "W", "N", "P", "F", "C"]
)
TILE_INDEX = {t: i for i, t in enumerate(TILE_TYPES)}
WINDS = ["E", "S", "W", "N"]


def tile_type(pai: str) -> str:
    """去掉赤牌后缀：5mr -> 5m。"""
    return pai[:-1] if pai.endswith("r") else pai


def sort_tiles(tiles):
    return sorted(tiles, key=lambda t: (TILE_INDEX.get(tile_type(t), 99), t))


class KyokuState:
    """一局（东一局、东二局……）的重放状态。只保留能从牌谱公开看到的信息。"""

    def __init__(self, ev: dict):
        self.bakaze = ev["bakaze"]
        self.kyoku = ev["kyoku"]
        self.honba = ev["honba"]
        self.kyotaku = ev["kyotaku"]
        self.oya = ev["oya"]
        self.scores = list(ev["scores"])
        self.dora_markers = [ev["dora_marker"]]
        # 四家起手都在牌谱里，但只有自家的可以进输入
        self.hands = [list(h) for h in ev["tehais"]]
        self.melds = [[] for _ in range(4)]      # 公开
        self.discards = [[] for _ in range(4)]   # 公开（牌河）
        self.reach = [False] * 4                 # 立直宣言后即置 True
        self.rinshan = [False] * 4               # 本次打牌是否岭上
        self.just_melded = [False] * 4           # 本次打牌是否紧跟自家鸣牌
        self.pending_kan_dora = 0                # 已杠、但牌谱里还没出现对应 dora 事件的次数
        self.disc_seq = [0, 0, 0, 0]             # 每家累计打出次数（不因鸣牌回退）
        self.dec_seq = [0, 0, 0, 0]              # 每家已产出的决策点序号；杠会让它比 disc_seq 多走一步
        # 食替（喰い替え）禁止：鸣牌后本巡不能打的牌种。打出后清空。
        self.forbidden = [set() for _ in range(4)]


class Extractor:
    def __init__(self, out_path: Path, write: bool, max_samples: int):
        self.out_path = out_path
        self.write = write
        self.max_samples = max_samples

        self.games_seen = 0
        self.games_used = 0
        self.samples = 0
        self.bad_games = 0
        self.dahai_total = 0
        self.no_legal = 0
        self.preview_dora = 0   # 靠向后看一条事件补进新宝牌的样本数
        self.forbidden_label = 0  # 实际打出被食替禁止的牌（应为 0，出现即说明规则实现有误）
        self.by_n_legal = {}
        self._fh = None

    # ---------- 输出 ----------

    def open(self):
        if not self.write:
            return
        self.out_path.parent.mkdir(parents=True, exist_ok=True)
        if self.out_path.suffix == ".gz":
            self._fh = gzip.open(self.out_path, "wt", encoding="utf-8", newline="\n", compresslevel=6)
        else:
            self._fh = self.out_path.open("w", encoding="utf-8", newline="\n")

    def close(self):
        if self._fh:
            self._fh.close()
            self._fh = None

    def emit(self, sample: dict):
        self.samples += 1
        n = sample["meta"]["n_legal"]
        self.by_n_legal[n] = self.by_n_legal.get(n, 0) + 1
        if self._fh:
            self._fh.write(json.dumps(sample, ensure_ascii=False, separators=(",", ":")) + "\n")

    @property
    def full(self) -> bool:
        return bool(self.max_samples) and self.samples >= self.max_samples

    # ---------- 单局 ----------

    def run_game(self, row: dict, kyoku_first: int, aka_flag: bool) -> bool:
        """重放一局对局，产出样本。返回是否顺利走完。"""
        events = [json.loads(line) for line in row["events"].splitlines() if line.strip()]
        state = None
        kyoku_index = -1
        ok = True

        for i, ev in enumerate(events):
            t = ev["type"]

            if t == "start_kyoku":
                kyoku_index += 1
                state = KyokuState(ev)
                continue
            if state is None:
                continue

            if t == "tsumo":
                actor = ev["actor"]
                state.hands[actor].append(ev["pai"])
                state.just_melded[actor] = False
                continue

            if t == "dahai":
                actor = ev["actor"]
                pai = ev["pai"]
                hand = state.hands[actor]
                self.dahai_total += 1
                # 每一次打牌都是一个决策点（无论是否产出样本），序号据此递增
                state.dec_seq[actor] += 1

                # ---- 决策点判定 ----
                # 扣掉食替禁止的牌种：鸣牌后本巡不能打所鸣之牌、以及筋方向那张
                types_in_hand = {tile_type(x) for x in hand} - state.forbidden[actor]
                n_legal = len(types_in_hand)
                if pai in hand and tile_type(pai) in state.forbidden[actor]:
                    self.forbidden_label += 1
                if n_legal > 1 and pai in hand:
                    # 杠已成立、但牌谱把新宝牌记在这张打牌之后：按规则视为此刻已公开
                    preview = []
                    if (
                        state.pending_kan_dora > 0
                        and i + 1 < len(events)
                        and events[i + 1]["type"] == "dora"
                    ):
                        preview = [events[i + 1]["dora_marker"]]
                        self.preview_dora += 1
                    self._emit_sample(
                        row, state, kyoku_index, actor, pai, types_in_hand, preview, state.dec_seq[actor]
                    )
                    if self.full:
                        return ok
                elif n_legal <= 1:
                    self.no_legal += 1

                # ---- 推进状态 ----
                if pai in hand:
                    hand.remove(pai)
                else:
                    ok = False  # 重放与牌谱对不上，本局作废
                    break
                state.discards[actor].append(pai)
                state.disc_seq[actor] += 1
                state.forbidden[actor].clear()   # 食替限制只作用于鸣牌后的那一张
                state.rinshan[actor] = False
                state.just_melded[actor] = False
                continue

            if t in ("chi", "pon", "daiminkan"):
                actor, target = ev["actor"], ev["target"]
                for c in ev["consumed"]:
                    if c in state.hands[actor]:
                        state.hands[actor].remove(c)
                state.melds[actor].append(
                    {"type": t, "tiles": sort_tiles(list(ev["consumed"]) + [ev["pai"]]), "from": target}
                )
                # 食替（喰い替え）禁止：所鸣之牌不能打；两面吃还要禁「另一边」那张
                called = TILE_INDEX[tile_type(ev["pai"])]
                state.forbidden[actor].add(TILE_TYPES[called])
                if t == "chi":
                    cons = sorted(TILE_INDEX[tile_type(c)] for c in ev["consumed"])
                    lo, hi = cons[0], cons[-1]
                    if called < lo and hi % 9 < 8:      # 如 56s 吃 4s，禁 7s
                        state.forbidden[actor].add(TILE_TYPES[hi + 1])
                    elif called > hi and lo % 9 != 0:   # 如 56s 吃 7s，禁 4s
                        state.forbidden[actor].add(TILE_TYPES[lo - 1])
                # 被鸣走的那张牌从对方牌河移除
                if state.discards[target] and state.discards[target][-1] == ev["pai"]:
                    state.discards[target].pop()
                state.just_melded[actor] = True
                if t == "daiminkan":
                    state.rinshan[actor] = True
                    state.pending_kan_dora += 1
                continue

            if t == "ankan":
                actor = ev["actor"]
                for c in ev["consumed"]:
                    if c in state.hands[actor]:
                        state.hands[actor].remove(c)
                state.melds[actor].append({"type": "ankan", "tiles": sort_tiles(list(ev["consumed"])), "from": actor})
                state.rinshan[actor] = True
                state.pending_kan_dora += 1
                continue

            if t == "kakan":
                actor = ev["actor"]
                pai = ev["pai"]
                if pai in state.hands[actor]:
                    state.hands[actor].remove(pai)
                else:
                    ok = False
                    break
                state.melds[actor].append({"type": "kakan", "tiles": sort_tiles(list(ev["consumed"]) + [pai]), "from": actor})
                state.rinshan[actor] = True
                state.pending_kan_dora += 1
                continue

            if t == "dora":
                state.dora_markers.append(ev["dora_marker"])
                state.pending_kan_dora = max(0, state.pending_kan_dora - 1)
                continue

            if t == "reach":
                state.reach[ev["actor"]] = True
                continue

            if t in ("hora", "ryukyoku", "end_kyoku"):
                state = None  # 一局结束
                continue

        return ok

    def _emit_sample(self, row, state, kyoku_index, actor, pai, types_in_hand, extra_dora, dec_seq):
        # 暗杠不算公开信息：他家的暗杠只暴露「有一个暗杠」，不暴露牌面
        melds_view = []
        for seat in range(4):
            seat_melds = []
            for m in state.melds[seat]:
                if m["type"] == "ankan" and seat != actor:
                    seat_melds.append({"type": "ankan", "tiles": None})
                else:
                    seat_melds.append(m)
            melds_view.append(seat_melds)

        self.emit(
            {
                "schema": "v0",
                "game_id": row["game_id"],
                "source": row["source"],
                "kyoku_index": kyoku_index,
                "input": {
                    "self": actor,
                    "jikaze": WINDS[(actor - state.oya) % 4],
                    "bakaze": state.bakaze,
                    "kyoku": state.kyoku,
                    "honba": state.honba,
                    "kyotaku": state.kyotaku,
                    "scores": state.scores.copy(),
                    "turn": len(state.discards[actor]) + 1,
                    "tehai": sort_tiles(state.hands[actor]),
                    "melds": melds_view,
                    # emit may buffer the row until the game ends. Snapshot all
                    # four rivers before the current discard or a later call.
                    "discards": [river.copy() for river in state.discards],
                    "dora_markers": state.dora_markers + extra_dora,
                    "reach": state.reach.copy(),
                    "rinshan": state.rinshan[actor],
                    "after_meld": state.just_melded[actor],
                },
                "legal": [t for t in TILE_TYPES if t in types_in_hand],
                "label": pai,
                "meta": {
                    "n_legal": len(types_in_hand),
                    "hand_tiles": len(state.hands[actor]),
                    "kyoku_first": row.get("kyoku_first", 0),
                    # 这一手是该家在本局的第几次打出（1 开始，不因鸣牌回退）
                    "disc_seq": state.disc_seq[actor] + 1,
                    # 这一手是该家在本局的第几个决策点（杠前后会是两个不同的点，用它做唯一键）
                    "dec_seq": dec_seq,
                },
            }
        )


def run(args) -> None:
    raw_dir = Path(args.raw_dir)
    if not raw_dir.is_dir():
        sys.exit(f"原始目录不存在：{raw_dir}")

    shards = sorted(raw_dir.glob("*.parquet"))
    if args.only:
        shards = [p for p in shards if args.only in p.name]
    if not shards:
        sys.exit(f"未找到 parquet 文件：{raw_dir}")

    sources = {s.strip() for s in args.sources.split(",") if s.strip()} or None
    out_path = Path(args.out)

    ex = Extractor(out_path, write=not args.no_write, max_samples=args.max_samples)
    ex.open()
    started = time.time()

    print(f"输入：{raw_dir}   shard 数：{len(shards)}")
    print(f"source 过滤：{sorted(sources) if sources else '不过滤'}")
    print(f"局数上限：{args.games or '不限'}   样本上限：{args.max_samples or '不限'}")
    print(f"输出：{'不落盘' if args.no_write else out_path}\n")

    try:
        for shard in shards:
            pf = pq.ParquetFile(shard)
            for batch in pf.iter_batches(batch_size=BATCH_SIZE, columns=COLUMNS):
                for row in batch.to_pylist():
                    if args.games and ex.games_seen >= args.games:
                        raise StopIteration
                    if sources and row["source"] not in sources:
                        continue
                    ex.games_seen += 1
                    ok = ex.run_game(row, row.get("kyoku_first", 0), row.get("aka_flag", True))
                    if ok:
                        ex.games_used += 1
                    else:
                        ex.bad_games += 1
                    if ex.full:
                        raise StopIteration
                    if PROGRESS_EVERY and ex.games_seen % PROGRESS_EVERY == 0:
                        print(
                            f"  {ex.games_seen} 局 / {ex.samples} 样本 "
                            f"({ex.games_seen / max(time.time() - started, 1e-9):.0f} 局/s)",
                            flush=True,
                        )
    except StopIteration:
        pass
    finally:
        ex.close()

    elapsed = time.time() - started
    print("\n=== 汇总 ===")
    print(f"扫描局数：{ex.games_seen}（成功重放 {ex.games_used}，作废 {ex.bad_games}）")
    print(f"打牌事件：{ex.dahai_total}（其中合法动作数 ≤ 1 的 {ex.no_legal} 个不计入）")
    print(f"样本数：{ex.samples}（其中 {ex.preview_dora} 个补入了记在打牌之后的杠宝牌）")
    if ex.forbidden_label:
        print(f"⚠️ 有 {ex.forbidden_label} 次实际打出了被食替禁止的牌，规则实现需复查")
    if ex.games_used:
        print(f"平均样本/局：{ex.samples / ex.games_used:.1f}")
    print(f"合法动作数分布：{dict(sorted(ex.by_n_legal.items()))}")
    print(f"耗时：{elapsed:.1f}s")

    if not args.no_write and out_path.exists():
        size = out_path.stat().st_size
        per = size / ex.samples if ex.samples else 0
        print(f"输出体积：{size / 1e6:.2f} MB（{size:,} 字节）")
        print(f"平均每样本：{per:.0f} 字节")
        if ex.samples:
            print(f"外推 —— 5000 局（≈{509 * 5000 / 1e6:.1f}M 样本）：{per * 509 * 5000 / 1e9:.2f} GB")
            print(f"外推 —— 全量 1.1e9 样本：{per * 1.1e9 / 1e9:.0f} GB")


def main() -> None:
    parser = argparse.ArgumentParser(description="抽取何切决策点样本")
    parser.add_argument("--raw-dir", default=str(DEFAULT_RAW_DIR))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    parser.add_argument("--only", default="", help="只处理文件名含该子串的 shard")
    parser.add_argument("--sources", default="", help="只取这些 source，逗号分隔（dev 用 dataset）")
    parser.add_argument("--games", type=int, default=0, help="最多扫描多少局，0 表示不限")
    parser.add_argument("--max-samples", type=int, default=0, help="样本上限，0 表示不限")
    parser.add_argument("--no-write", action="store_true", help="只统计，不落盘")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
