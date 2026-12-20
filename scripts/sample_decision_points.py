#!/usr/bin/env python3
"""Create a deterministic, proportional sample of decision-point JSONL."""

import argparse
import gzip
import hashlib
import json
import math
import heapq
from collections import Counter
from pathlib import Path


def opener(path: Path, mode: str):
    return gzip.open(path, mode, encoding="utf-8") if path.suffix == ".gz" else path.open(mode, encoding="utf-8")


def sample_key(sample: dict) -> str:
    meta = sample.get("meta", {})
    return "|".join(
        str(value)
        for value in (
            sample.get("game_id", ""),
            sample.get("kyoku_index", ""),
            sample.get("input", {}).get("self", ""),
            meta.get("disc_seq", sample.get("input", {}).get("turn", "")),
        )
    )


def candidate_bucket(count: int) -> str:
    if count <= 7:
        return "2-7"
    if count <= 9:
        return "8-9"
    if count <= 11:
        return "10-11"
    if count <= 13:
        return "12-13"
    return "14+"


def has_meld(sample: dict) -> bool:
    state = sample.get("input", {})
    seat = state.get("self")
    melds = state.get("melds", {})
    if isinstance(melds, list):
        return isinstance(seat, int) and 0 <= seat < len(melds) and bool(melds[seat])
    return bool(melds.get(str(seat), melds.get(seat, [])))


def stratum(sample: dict, dimensions: tuple[str, ...]) -> str:
    values = []
    for dimension in dimensions:
        if dimension == "n_legal":
            values.append(candidate_bucket(len(sample.get("legal", []))))
        elif dimension == "has_meld":
            values.append("meld" if has_meld(sample) else "closed")
        else:
            raise ValueError(f"unsupported stratum dimension: {dimension}")
    return ":".join(values)


def allocation(counts: Counter, target: int) -> dict[str, int]:
    if target >= sum(counts.values()):
        return dict(counts)
    raw = {key: target * count / sum(counts.values()) for key, count in counts.items()}
    result = {key: min(counts[key], math.floor(value)) for key, value in raw.items()}
    remaining = target - sum(result.values())
    order = sorted(raw, key=lambda key: (raw[key] - result[key], counts[key]), reverse=True)
    for key in order[:remaining]:
        result[key] += 1
    return result


def priority(seed: str, key: str) -> int:
    digest = hashlib.sha256(f"{seed}|{key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sample decision-point JSONL deterministically")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--target", type=int, required=True)
    parser.add_argument("--seed", default="evaluation-audit-v1")
    parser.add_argument("--strata", default="n_legal,has_meld")
    parser.add_argument("--manifest", default="")
    args = parser.parse_args()

    if args.target <= 0:
        parser.error("--target must be positive")
    dimensions = tuple(item.strip() for item in args.strata.split(",") if item.strip())
    if not dimensions:
        parser.error("--strata must not be empty")

    input_path = Path(args.input)
    counts = Counter()
    total = 0
    with opener(input_path, "rt") as source:
        for line in source:
            sample = json.loads(line)
            counts[stratum(sample, dimensions)] += 1
            total += 1

    targets = allocation(counts, min(args.target, total))
    heaps = {key: [] for key in targets}
    with opener(input_path, "rt") as source:
        for line in source:
            sample = json.loads(line)
            group = stratum(sample, dimensions)
            limit = targets[group]
            if limit == 0:
                continue
            item = (priority(args.seed, sample_key(sample)), sample_key(sample), line)
            heap = heaps[group]
            if len(heap) < limit:
                heapq.heappush(heap, (-item[0], item[1], item[2]))
            elif item[0] < -heap[0][0]:
                heapq.heapreplace(heap, (-item[0], item[1], item[2]))

    selected = []
    for group, heap in heaps.items():
        selected.extend((item[1], item[2]) for item in heap)
    selected.sort(key=lambda item: item[0])

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as output:
        for _, line in selected:
            output.write(line)

    manifest = {
        "input": str(input_path),
        "output": str(output_path),
        "seed": args.seed,
        "strata": list(dimensions),
        "input_rows": total,
        "selected_rows": len(selected),
        "population_by_stratum": dict(sorted(counts.items())),
        "target_by_stratum": dict(sorted(targets.items())),
    }
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if args.manifest:
        manifest_path = Path(args.manifest)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
