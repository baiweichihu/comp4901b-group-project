#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用 Mortal v3（onnx）为每个「何切」决策点产出参照分布。

做三件事：
1. 用 libriichi 的 PlayerState 逐事件重放整局牌谱（它提供 Mortal 训练时用的 obs v3 编码）；
2. 在「某人可以打牌」的时刻取 obs 与 mask，喂给 mortal.onnx 得到 46 维 Q 值；
3. 把 Q 值折算成 34 种牌的分布（softmax），写成 JSONL。

关键细节：
- Mortal 的动作空间是 46 维：0–33 = 打 34 种牌，34–36 = 打赤五（5mr/5pr/5sr），
  37 立直、38–40 吃、41 碰、42 杠、43 和了、44 九种九牌、45 pass。
  我们只关心打牌，所以把 34–36 合并回对应的 5m/5p/5s：tile_q = max(q[tile], q[aka])。
- 手牌里只有赤五时，mask[正常下标] 仍是 false，真正为 true 的是赤五那一位；合并后恢复正常。
- 决策点定义与 `extract_decision_points.py` 一致：某人可打牌、且手牌牌种数 > 1。

依赖（都不进仓库）：libriichi（从 Mortal 源码编译，AGPL-3.0-or-later）、onnxruntime、
以及 HF 上的 `hhim8826/mortal3-b40c192/mortal.onnx`。

用法：
    python scripts/mortal_reference.py --games games.jsonl --onnx /path/mortal.onnx --out ref.jsonl
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

TILE_TYPES = (
    [f"{n}m" for n in range(1, 10)]
    + [f"{n}p" for n in range(1, 10)]
    + [f"{n}s" for n in range(1, 10)]
    + ["E", "S", "W", "N", "P", "F", "C"]
)
# 赤五在动作空间里的下标 -> 合并到的牌种下标
AKA_TO_TILE = {34: 4, 35: 13, 36: 22}   # 5mr -> 5m(4), 5pr -> 5p(13), 5sr -> 5s(22)


def softmax(x: np.ndarray) -> np.ndarray:
    z = x - np.max(x)
    e = np.exp(z)
    return e / e.sum()


def main() -> None:
    ap = argparse.ArgumentParser(description="Mortal 参照输出")
    ap.add_argument("--games", required=True, help="整局牌谱 JSONL（events 为对象数组）")
    ap.add_argument("--onnx", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit-games", type=int, default=0)
    ap.add_argument(
        "--keys",
        default="",
        help="决策点样本 JSONL；只对这些 (game_id, kyoku_index, seat, turn) 做推理，省时间也省传输",
    )
    args = ap.parse_args()

    keys = None
    if args.keys:
        keys = set()
        with open(args.keys, encoding="utf-8") as fh:
            for line in fh:
                s = json.loads(line)
                meta = s.get("meta", {})
                seq = meta.get("disc_seq") or s["input"]["turn"]
                keys.add((s["game_id"], s["kyoku_index"], s["input"]["self"], seq))
        print(f"目标决策点 {len(keys)} 个", flush=True)

    try:
        import libriichi
        import onnxruntime as ort
    except ImportError as exc:
        sys.exit(f"缺依赖：{exc}")

    PS = libriichi.state.PlayerState
    sess = ort.InferenceSession(args.onnx, providers=["CPUExecutionProvider"])
    print("onnx 输入:", [(i.name, i.shape) for i in sess.get_inputs()], flush=True)

    n_games = 0
    n_points = 0
    n_bad = 0
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(args.games, encoding="utf-8") as gf, out_path.open("w", encoding="utf-8", newline="\n") as of:
        for line in gf:
            if args.limit_games and n_games >= args.limit_games:
                break
            game = json.loads(line)
            events = game["events"]
            states = [PS(i) for i in range(4)]
            kyoku_index = -1
            disc_count = [0, 0, 0, 0]
            pending = {}      # seat -> 该决策点的 obs 等信息
            n_games += 1

            for ev in events:
                if ev["type"] == "start_kyoku":
                    kyoku_index += 1
                    disc_count = [0, 0, 0, 0]
                    dec_count = [0, 0, 0, 0]
                    pending.clear()

                # 打牌事件：把之前捕获的决策点补上标签
                if ev["type"] == "dahai":
                    seat = ev["actor"]
                    rec = pending.pop(seat, None)
                    if rec is not None:
                        rec["label"] = ev["pai"]
                        of.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        n_points += 1
                    disc_count[seat] += 1

                # 该家选择「杠」而不是打牌：先前捕获的「可打牌」不是本局的打牌决策，作废
                if ev["type"] in ("ankan", "kakan", "daiminkan"):
                    pending.pop(ev["actor"], None)
                elif ev["type"] in ("hora", "ryukyoku"):
                    pending.clear()

                # 推进 4 个状态
                payload = json.dumps(ev, ensure_ascii=False)
                try:
                    cans_list = [st.update(payload) for st in states]
                except Exception:
                    n_bad += 1
                    break

                # 谁能打牌 -> 现在就是他的决策点
                for seat, cans in enumerate(cans_list):
                    if not cans.can_discard or seat in pending:
                        continue
                    # 键用「该家累计打出次数 + 1」，与抽取脚本的 disc_seq 一致；
                    # 杠不产生弃牌，故不会与杠后那次打牌撞键（杠前的待用记录已在上面作废）
                    turn = disc_count[seat] + 1
                    if keys is not None and (
                        game["game_id"], kyoku_index, seat, turn
                    ) not in keys:
                        continue
                    st = states[seat]
                    obs, mask = st.encode_obs(3, False)
                    legal = np.zeros(34, dtype=bool)
                    for i in range(34):
                        legal[i] = bool(mask[i])
                    for aka_idx, tile_idx in AKA_TO_TILE.items():
                        if mask[aka_idx]:
                            legal[tile_idx] = True
                    if legal.sum() < 2:
                        continue
                    # 推理只跑目标决策点：否则 3000 局要跑上百万次前向
                    q = sess.run(None, {"obs": obs[None], "mask": mask[None]})[0][0]
                    tile_q = q[:34].astype(np.float64).copy()
                    for aka_idx, tile_idx in AKA_TO_TILE.items():
                        if mask[aka_idx]:
                            tile_q[tile_idx] = max(tile_q[tile_idx], float(q[aka_idx]))
                    probs = np.zeros(34)
                    probs[legal] = softmax(tile_q[legal])
                    pending[seat] = {
                        "game_id": game["game_id"],
                        "kyoku_index": kyoku_index,
                        "seat": seat,
                        "turn": turn,
                        "n_legal": int(legal.sum()),
                        "q": [round(float(v), 4) for v in tile_q],
                        "probs": [round(float(v), 6) for v in probs],
                    }

            if n_games % 100 == 0:
                print(f"  {n_games} 局 / {n_points} 个决策点", flush=True)

    print(f"完成：{n_games} 局，{n_points} 个决策点，异常局 {n_bad}")


if __name__ == "__main__":
    main()
