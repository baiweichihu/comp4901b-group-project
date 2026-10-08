#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""扫描 tenhou/mjai 数据，汇总事件类型、字段并集与牌张写法。

用于给 docs/data-format.md 提供事实依据：只靠少量样本写文档会漏掉罕见事件。

用法：
    python scripts/inspect_events.py data/raw/tenhou-release-00005.parquet --limit-games 1000
    python scripts/inspect_events.py data/processed/xxx.jsonl --limit-games 1000
    python scripts/inspect_events.py data/raw/xxx.parquet --no-progress

输入可以是原始 parquet（推荐，provenance 更干净）或已转换的 JSONL。
进度条写 stderr，只有一行的滚动显示；用 --no-progress 可以关掉。
"""

import argparse
import collections
import json
import re
import sys
import time
from pathlib import Path

# mjai 牌张写法：数牌 / 赤牌带 r 后缀 / 字牌
TILE_RE = re.compile(r"^(?:[0-9][mps]|[1-9][mps]r|[ESWNPFC])$")


class Progress:
    """极简进度条，写 stderr，不依赖第三方库。"""

    def __init__(self, total, enabled=True, width=30, stream=None):
        self.total = total  # None 表示总数未知，只显示已处理计数
        self.enabled = enabled
        self.width = width
        self.stream = stream or sys.stderr
        self.count = 0
        self.started = time.time()
        self._last_draw = 0.0

    def update(self, step=1):
        self.count += step
        if not self.enabled:
            return
        now = time.time()
        finished = self.total is not None and self.count >= self.total
        if not finished and now - self._last_draw < 0.1:
            return
        self._last_draw = now
        self._draw()

    def _draw(self):
        elapsed = time.time() - self.started
        rate = self.count / elapsed if elapsed > 0 else 0.0
        if self.total:
            ratio = min(self.count / self.total, 1.0)
            filled = int(self.width * ratio)
            bar = "#" * filled + "-" * (self.width - filled)
            tail = f"{self.count}/{self.total} {ratio * 100:5.1f}%"
        else:
            bar = "#" * self.width
            tail = f"{self.count}"
        eta = ""
        if self.total and rate > 0 and self.count < self.total:
            eta = f"  剩余约 {(self.total - self.count) / rate:.0f}s"
        self.stream.write(f"\r  [{bar}] {tail}  {rate:.0f} 局/s{eta}   ")
        self.stream.flush()

    def close(self):
        if not self.enabled:
            return
        self._draw()
        elapsed = time.time() - self.started
        self.stream.write(f"\r  扫描完成：{self.count} 局，用时 {elapsed:.1f}s{' ' * 40}\n")
        self.stream.flush()


def walk_strings(value):
    """递归取出嵌套结构里的所有字符串。"""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from walk_strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from walk_strings(item)


def count_total(path: Path):
    """parquet 取总行数；jsonl 未知，返回 None。"""
    if path.suffix == ".parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError:  # pragma: no cover
            return None
        return pq.ParquetFile(path).metadata.num_rows
    return None


def iter_games(path: Path, limit_games: int, progress=None):
    """逐局产出 events 列表，并推进进度。"""
    produced = 0
    if path.suffix == ".parquet":
        try:
            import pyarrow.parquet as pq
        except ImportError:  # pragma: no cover
            sys.exit("读取 parquet 需要 pyarrow：pip install pyarrow")
        parquet_file = pq.ParquetFile(path)
        for batch in parquet_file.iter_batches(batch_size=256, columns=["events"]):
            for events_raw in batch.to_pylist():
                yield [
                    json.loads(line)
                    for line in events_raw["events"].splitlines()
                    if line.strip()
                ]
                produced += 1
                if progress:
                    progress.update()
                if limit_games and produced >= limit_games:
                    return
    else:
        with path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                yield json.loads(line)["events"]
                produced += 1
                if progress:
                    progress.update()
                if limit_games and produced >= limit_games:
                    return


def main() -> None:
    parser = argparse.ArgumentParser(description="扫描 mjai 事件类型与字段")
    parser.add_argument("path", help="parquet 或 jsonl 文件")
    parser.add_argument("--limit-games", type=int, default=0, help="只扫前 N 局，0 表示全部")
    parser.add_argument("--max-samples", type=int, default=2, help="每个字段保留几个样例值")
    parser.add_argument("--no-progress", action="store_true", help="不显示进度条")
    args = parser.parse_args()

    path = Path(args.path)
    if not path.is_file():
        sys.exit(f"文件不存在：{path}")

    total = count_total(path)
    if total and args.limit_games:
        total = min(total, args.limit_games)
    progress = Progress(total, enabled=not args.no_progress)

    type_counts = collections.Counter()
    field_keys = collections.defaultdict(set)
    field_samples = collections.defaultdict(lambda: collections.defaultdict(list))
    tile_counts = collections.Counter()
    n_games = 0
    n_events = 0

    for events in iter_games(path, args.limit_games, progress):
        n_games += 1
        for event in events:
            n_events += 1
            etype = event.get("type", "<无 type 字段>")
            type_counts[etype] += 1
            for key, value in event.items():
                field_keys[etype].add(key)
                bucket = field_samples[etype][key]
                if len(bucket) < args.max_samples:
                    bucket.append(value)
                for s in walk_strings(value):
                    if TILE_RE.match(s):
                        tile_counts[s] += 1

    progress.close()

    print(f"文件：{path}")
    print(f"对局数：{n_games}   事件总数：{n_events}")
    print(f"事件类型数：{len(type_counts)}\n")

    print("=== 事件类型与出现次数（按次数降序）===")
    for etype, count in type_counts.most_common():
        print(f"{count:>10}  {etype}")

    print("\n=== 每种事件类型的字段并集与样例值 ===")
    for etype, _ in type_counts.most_common():
        keys = sorted(field_keys[etype])
        print(f"\n[{etype}]  字段数={len(keys)}")
        for key in keys:
            samples = field_samples[etype][key]
            shown = []
            for value in samples:
                text = json.dumps(value, ensure_ascii=False)
                shown.append(text if len(text) <= 60 else text[:57] + "...")
            print(f"    {key:<16} 例：{' | '.join(shown)}")

    print(f"\n=== 牌张写法（去重后 {len(tile_counts)} 种）===")
    suits = {"m": [], "p": [], "s": [], "z": []}
    for tile in sorted(tile_counts):
        if tile[-1] in "mps":
            suits[tile[-1]].append(tile)
        else:
            suits["z"].append(tile)
    for key, label in (("m", "万 m"), ("p", "筒 p"), ("s", "索 s"), ("z", "字牌")):
        print(f"  {label:<6}({len(suits[key])}): {' '.join(suits[key])}")

    red = [t for t in sorted(tile_counts) if t.endswith("r")]
    print(f"\n  赤牌写法（以 r 结尾）：{' '.join(red) if red else '（无）'}")
    zero = [t for t in sorted(tile_counts) if t[0] == "0"]
    print(f"  赤牌写法（以 0 开头）：{' '.join(zero) if zero else '（无）'}")

    print("\n=== 牌张出现次数（前 30）===")
    for tile, count in tile_counts.most_common(30):
        print(f"{count:>12}  {tile}")


if __name__ == "__main__":
    main()
