#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 game_id 清单从 parquet 里挑出整局牌谱，写成 JSONL（events 为对象数组）。

用途：参照输出（Mortal）需要按原样回放整局事件，而决策点样本只保留了单点信息。
用法：
    python scripts/select_games.py --ids need_ids.txt --out data/processed/games.jsonl
"""

import argparse
import json
import sys
from pathlib import Path

try:
    import pyarrow.parquet as pq
except ImportError:  # pragma: no cover
    sys.exit("需要 pyarrow：pip install pyarrow")

REPO_ROOT = Path(__file__).resolve().parents[1]
BATCH = 256


def main() -> None:
    ap = argparse.ArgumentParser(description="按 game_id 挑选整局牌谱")
    ap.add_argument("--ids", required=True, help="每行一个 game_id 的文本文件")
    ap.add_argument("--out", required=True)
    ap.add_argument("--raw-dir", default=str(REPO_ROOT / "data" / "raw"))
    ap.add_argument("--only", default="", help="只扫文件名含该子串的 shard")
    args = ap.parse_args()

    wanted = {line.strip() for line in Path(args.ids).read_text(encoding="utf-8").splitlines() if line.strip()}
    if not wanted:
        sys.exit("id 清单是空的")

    shards = sorted(Path(args.raw_dir).glob("*.parquet"))
    if args.only:
        shards = [p for p in shards if args.only in p.name]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    found = 0

    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        for shard in shards:
            pf = pq.ParquetFile(shard)
            for batch in pf.iter_batches(batch_size=BATCH, columns=["game_id", "source", "events"]):
                for row in batch.to_pylist():
                    if row["game_id"] not in wanted:
                        continue
                    events = [json.loads(x) for x in row["events"].splitlines() if x.strip()]
                    fh.write(
                        json.dumps(
                            {"game_id": row["game_id"], "source": row["source"], "events": events},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    found += 1
            print(f"{shard.name}: 累计找到 {found} 局", flush=True)

    print(f"写出 {found} 局 / 需要 {len(wanted)} 局 → {out_path}")


if __name__ == "__main__":
    main()
