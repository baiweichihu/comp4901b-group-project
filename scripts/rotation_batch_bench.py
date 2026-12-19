#!/usr/bin/env python3
"""Interleaved cross-state rotation benchmark; requires the frozen GPU environment."""
import argparse
import json
import math
import statistics
import time
from pathlib import Path

import numpy as np

from anyjev_readout import build_question_text, build_state
from discard_facts import discard_facts, conflict_options


def softmax(lp):
    x = np.asarray(lp, dtype=np.float64)
    x = np.exp(x - x.max())
    return x / x.sum()


def tile_type(tile):
    return tile[:-1] if tile.endswith("r") else tile


def logistic(model, feature):
    z = model["bias"] + sum(w * ((x - m) / s) for w, x, m, s in
                             zip(model["weights"], feature, model["means"], model["scales"]))
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def margin2(matrix, k):
    from anyjev.calibrate.permute import cyclic_shifts, marginalize
    p = marginalize(np.asarray(matrix[:2]), cyclic_shifts(k)[:2], "logmean")
    return float(np.sort(p)[-1] - np.sort(p)[-2])


def shanten_features(row):
    sample = row["sample"]
    facts = discard_facts(sample)
    legal = sample["legal"]
    best = min(facts[t][0] for t in legal)
    opts = [t for t in legal if facts[t][0] == best]
    ukeire = sorted((facts[t][1] for t in opts), reverse=True)
    gap = -1.0 if len(opts) == 1 else float(ukeire[0] - ukeire[1])
    efficient, safe = conflict_options(sample, facts)
    conflict = bool(efficient - safe)
    if conflict != bool(row["conflict"]):
        raise ValueError(f"locked conflict label differs: {row['key']}")
    return float(len(opts)), gap, conflict


def make_scorer(args):
    import torch
    from anyjev import Question
    from anyjev.calibrate.permute import cyclic_shifts
    from anyjev.readout import build_prompt, render_chat_parts, resolve_labels
    from anyjev.backends.hf import HFBackend
    from peft import PeftModel
    from transformers import AutoModelForCausalLM

    original = AutoModelForCausalLM.from_pretrained
    def load_adapter(name, *rest, **kw):
        return PeftModel.from_pretrained(original(name, *rest, **kw), args.adapter).merge_and_unload()
    AutoModelForCausalLM.from_pretrained = load_adapter
    try:
        backend = HFBackend(args.model, dtype="float16", batch_size=14, local_files_only=True,
                            attn_implementation="sdpa", device_map={"": "cuda"})
    finally:
        AutoModelForCausalLM.from_pretrained = original
    tok = backend.tokenizer

    def score(rows, spans):
        groups, ids = [], []
        for row, (start, stop) in zip(rows, spans):
            sample = row["sample"]
            legal = sample["legal"]
            q = Question.choice(build_question_text(sample), legal, name="discard")
            parts = [render_chat_parts(tok, build_prompt(build_state(sample), q, perm,
                                                         labels=resolve_labels(tok, q)[0]))
                     for perm in cyclic_shifts(len(legal))[start:stop]]
            prefixes = {p for p, _ in parts}
            if len(prefixes) != 1:
                raise ValueError("rotation prompts lost their common prefix")
            groups.append((parts[0][0], [s for _, s in parts]))
            ids.append(resolve_labels(tok, q)[1])
        return backend.score_shared(groups, ids)
    return backend, score, torch


def run_policy(name, rows, score, lock, torch):
    from anyjev.calibrate.permute import cyclic_shifts, marginalize
    ks = [len(r["sample"]["legal"]) for r in rows]
    matrices = [[] for _ in rows]
    if name in ("all_K", "fixed_min2K"):
        stops = ks if name == "all_K" else [min(2, k) for k in ks]
        scored = score(rows, [(0, n) for n in stops])
        matrices = [[softmax(lp).tolist() for lp in x] for x in scored]
    else:
        scored = score(rows, [(0, min(2, k)) for k in ks])
        matrices = [[softmax(lp).tolist() for lp in x] for x in scored]
        more_rows, more_spans, more_idx = [], [], []
        for i, (row, k, matrix) in enumerate(zip(rows, ks, matrices)):
            if k <= 2:
                continue
            margin = margin2(matrix, k)
            feature = [math.log(k), margin]
            if name == "B":
                feature += list(shanten_features(row))
            obj = lock["models"][name]
            if logistic(obj["model"], feature) >= obj["threshold"]:
                more_rows.append(row); more_spans.append((2, k)); more_idx.append(i)
        if more_rows:
            rest = score(more_rows, more_spans)
            for i, row_scores in zip(more_idx, rest):
                matrices[i].extend(softmax(lp).tolist() for lp in row_scores)
    records = []
    for row, k, matrix in zip(rows, ks, matrices):
        dist = marginalize(np.asarray(matrix), cyclic_shifts(k)[:len(matrix)], "logmean")
        legal = row["sample"]["legal"]
        records.append(dict(key=row["key"], game_id=row["sample"]["game_id"],
                             choice=legal[int(np.argmax(dist))], rotations=len(matrix), k=k,
                             human=row["label"], human_hit=(tile_type(legal[int(np.argmax(dist))]) ==
                                                            tile_type(row["label"]))))
    return records


def load_rows(path):
    return [json.loads(line) for line in path.open(encoding="utf8")]


def main():
    ap = argparse.ArgumentParser()
    for name in ("data", "reference", "split", "lock", "out", "model", "adapter"):
        ap.add_argument("--" + name, required=True, type=Path if name in ("data", "reference", "split", "lock", "out") else str)
    ap.add_argument("--batch-sizes", default="1,4,8,16")
    ap.add_argument("--warmup-rows", type=int, default=12)
    ap.add_argument("--repeats", type=int, default=2)
    args = ap.parse_args()
    sizes = [int(x) for x in args.batch_sizes.split(",")]
    if any(x < 1 for x in sizes) or len(set(sizes)) != len(sizes):
        raise ValueError("batch sizes must be unique positive integers")
    rows = load_rows(args.data)
    refs = {tuple(x["key"]): x for x in load_rows(args.reference)}
    split = json.loads(args.split.read_text())
    lock = json.loads(args.lock.read_text())
    keys = {tuple(x["key"]) for x in split["assignment"] if x["split"] == "validation"}
    val = [r for r in rows if tuple(r["key"]) in keys]
    if len(val) != 1999:
        raise ValueError(f"expected 1999 held-out development rows; got {len(val)}")
    backend, score, torch = make_scorer(args)
    names = ("all_K", "fixed_min2K", "A", "B")
    for row in val[:args.warmup_rows]:
        for name in names:
            run_policy(name, [row], score, lock, torch)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.out.exists():
        raw = args.out.read_bytes(); raw = raw[:raw.rfind(b"\n") + 1]
        if args.out.stat().st_size != len(raw):
            args.out.write_bytes(raw)
        done = {(x["batch_size"], x["repeat"], x["batch_index"], x["policy"])
                for x in (json.loads(s) for s in raw.splitlines())}
    policies = list(names)
    for batch_size in sizes:
        batches = [val[i:i + batch_size] for i in range(0, len(val), batch_size)]
        for repeat in range(args.repeats):
            for bi, batch in enumerate(batches):
                order = policies[(bi + repeat) % 4:] + policies[:(bi + repeat) % 4]
                for name in order:
                    tag = (batch_size, repeat, bi, name)
                    if tag in done:
                        continue
                    torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats()
                    start = time.perf_counter()
                    recs = run_policy(name, batch, score, lock, torch)
                    torch.cuda.synchronize(); elapsed = time.perf_counter() - start
                    peak = int(torch.cuda.max_memory_allocated())
                    if name == "all_K":
                        for rec in recs:
                            if rec["choice"] != refs[tuple(rec["key"])]["choice"]:
                                raise ValueError(f"all_K differs from saved point prediction: {rec['key']}")
                    record = dict(batch_size=batch_size, repeat=repeat, batch_index=bi, policy=name,
                                  rows=len(batch), elapsed_seconds=elapsed,
                                  latency_per_state_seconds=elapsed / len(batch),
                                  peak_memory_allocated_bytes=peak, predictions=recs)
                    with args.out.open("a", encoding="utf8") as out:
                        out.write(json.dumps(record, separators=(",", ":")) + "\n")
                        out.flush()
                print(f"batch_size={batch_size} repeat={repeat + 1}/{args.repeats} "
                      f"batch={bi + 1}/{len(batches)}", flush=True)
    print(json.dumps(dict(status="complete", rows=len(val), games=len({r['sample']['game_id'] for r in val}),
                          batch_sizes=sizes, repeats=args.repeats, policies=names,
                          backend_batch_cap=14, output=str(args.out))))


if __name__ == "__main__":
    main()
