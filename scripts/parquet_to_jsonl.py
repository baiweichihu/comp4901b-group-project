#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 data/raw/ 下的 tenhou parquet shard 转成 JSONL，输出到 data/processed/。

每一行 = 一局完整对局，字段为 parquet 的 6 列，其中 `events` 由
「一行一个 JSON 事件」的字符串解析为事件对象数组。

用法（在任意目录均可，路径基于脚本位置）：
    python scripts/parquet_to_jsonl.py                       # 转换 data/raw 下全部 shard
    python scripts/parquet_to_jsonl.py --limit-games 50      # 每个 shard 只转 50 局，用于试跑
    python scripts/parquet_to_jsonl.py --only tenhou-new     # 只转文件名含该子串的 shard

产物：
    data/processed/<shard 名>.jsonl          每行一局（UTF-8 无 BOM）
    data/processed/<shard 名>.sample.json    前若干局的缩进美化版，供肉眼查看

注意：本脚本不是字节级无损。json.loads -> json.dumps 会保留键序，
但会规范化转义与空白。原始 parquet 始终是权威副本。
"""

import argparse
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
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "processed"

COLUMNS = ["game_id", "source", "kyoku_first", "aka_flag", "n_events", "events"]
BATCH_SIZE = 256
PROGRESS_EVERY = 5000


def convert_one(shard: Path, out_dir: Path, sample_games: int, limit_games: int) -> None:
    parquet_file = pq.ParquetFile(shard)
    total = parquet_file.metadata.num_rows

    out_path = out_dir / f"{shard.stem}.jsonl"
    sample_path = out_dir / f"{shard.stem}.sample.json"

    sample = []
    written = 0
    started = time.time()

    with out_path.open("w", encoding="utf-8", newline="\n") as fh:
        done = False
        for batch in parquet_file.iter_batches(batch_size=BATCH_SIZE, columns=COLUMNS):
            for row in batch.to_pylist():
                if limit_games and written >= limit_games:
                    done = True
                    break

                events = [
                    json.loads(line)
                    for line in row["events"].splitlines()
                    if line.strip()
                ]
                row["events"] = events
                row["n_events_parsed"] = len(events)

                fh.write(json.dumps(row, ensure_ascii=False) + "\n")

                if len(sample) < sample_games:
                    sample.append(row)

                written += 1
                if PROGRESS_EVERY and written % PROGRESS_EVERY == 0:
                    print(f"  {shard.name}: {written}/{total}", flush=True)

            if done:
                break

    if sample:
        with sample_path.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(sample, fh, ensure_ascii=False, indent=2)

    size_mb = out_path.stat().st_size / 1e6
    elapsed = time.time() - started
    rate = written / elapsed if elapsed > 0 else 0
    print(
        f"{shard.name}: {written}/{total} 局 -> {out_path.name} "
        f"({size_mb:.1f} MB, {elapsed:.1f}s, {rate:.0f} 局/s)",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="tenhou parquet shard -> JSONL")
    parser.add_argument("--raw-dir", default=str(DEFAULT_RAW_DIR))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    parser.add_argument(
        "--sample-games",
        type=int,
        default=3,
        help="另存一份前 N 局的缩进美化 JSON，0 表示不生成",
    )
    parser.add_argument(
        "--limit-games",
        type=int,
        default=0,
        help="每个 shard 最多转换多少局，0 表示全部（用于快速试跑）",
    )
    parser.add_argument("--only", default="", help="只处理文件名含该子串的 shard")
    args = parser.parse_args()

    raw_dir = Path(args.raw_dir)
    out_dir = Path(args.out_dir)

    if not raw_dir.is_dir():
        sys.exit(f"原始目录不存在：{raw_dir}")

    shards = sorted(raw_dir.glob("*.parquet"))
    if args.only:
        shards = [p for p in shards if args.only in p.name]
    if not shards:
        sys.exit(f"未找到 parquet 文件：{raw_dir}")

    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"输入：{raw_dir}")
    print(f"输出：{out_dir}")
    print(f"待处理：{len(shards)} 个 shard\n")

    for shard in shards:
        convert_one(shard, out_dir, args.sample_games, args.limit_games)

    print("\n完成。")


if __name__ == "__main__":
    main()
