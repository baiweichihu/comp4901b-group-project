"""Prepare and evaluate paired, unchanged-adapter inputs on dev decision points."""

import argparse
import hashlib
import math
import json
import time
from collections import Counter
from pathlib import Path

from anyjev_readout import build_question_text, build_state, tile_type
from baseline_eff import baseline_decision, shanten as baseline_shanten
from discard_facts import conflict_options, discard_facts


def read_jsonl(path):
    with open(path, encoding="utf-8") as stream:
        return [json.loads(line) for line in stream]


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 2**20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_predictions(rows, records):
    if len(rows) != len(records):
        raise ValueError("predictions do not cover the expected rows")
    keys = set()
    for row, record in zip(rows, records):
        key = tuple(record["key"])
        if key != tuple(row["key"]) or key in keys:
            raise ValueError(f"unexpected or repeated decision key: {key}")
        keys.add(key)
        legal = row["sample"]["legal"]
        distribution = record["distribution"]
        if set(distribution) != set(legal) or any(
            not isinstance(p, (int, float)) or not math.isfinite(p) or not 0 <= p <= 1
            for p in distribution.values()
        ) or not math.isclose(sum(distribution.values()), 1.0, abs_tol=1e-8):
            raise ValueError(f"invalid legal distribution: {key}")
        if record["choice"] != max(legal, key=distribution.__getitem__):
            raise ValueError(f"invalid top choice: {key}")
        if type(record["max_prompt_tokens"]) is not int or record["max_prompt_tokens"] <= 0:
            raise ValueError(f"invalid prompt length: {key}")


def load_verified_prefix(rows, args):
    from importlib.metadata import version

    manifest = json.loads(args.resume_manifest.read_text(encoding="utf-8"))
    if args.limit:
        raise ValueError("cannot limit a resumed paired evaluation")
    if (args.batch_size, args.max_shared_shifts) != tuple(manifest["batch_parameters"]):
        raise ValueError("readout batch parameters differ from original run")
    paths = [(args.data, manifest["cohort_sha256"]), (args.prior_original, manifest["prefix_sha256"])]
    paths.append((Path(manifest["legacy_evaluator"]), manifest["legacy_evaluator_sha256"]))
    for root, hashes in ((Path(args.model), manifest["model"]), (Path(args.adapter), manifest["adapter"]),
                         (Path(__file__).resolve().parent, manifest["prompt_sources"])):
        paths.extend((root / name, expected) for name, expected in hashes.items())
    for path, expected in paths:
        if sha256(path) != expected:
            raise ValueError(f"content identity check failed: {path}")
    for name, expected in manifest["versions"].items():
        if version(name) != expected:
            raise ValueError(f"version identity check failed: {name}")
    keys = {tuple(row["key"]) for row in rows}
    if len(keys) != len(rows):
        raise ValueError("duplicate cohort decision key")
    prefix = read_jsonl(args.prior_original)
    if len(prefix) != manifest["prefix_rows"] or not 0 < len(prefix) < len(rows):
        raise ValueError("incorrect original prefix length")
    validate_predictions(rows[:len(prefix)], prefix)
    return prefix


def prepare(path):
    rows = []
    keys = set()
    for sample in read_jsonl(path):
        state = sample["input"]
        if state["reach"][state["self"]]:
            continue
        key = (sample["game_id"], sample["kyoku_index"], state["self"], sample["meta"]["disc_seq"])
        label = tile_type(sample["label"])
        if key in keys or label not in sample["legal"] or len(set(sample["legal"])) != len(sample["legal"]):
            raise ValueError(f"invalid key or legal options: {key}")
        keys.add(key)
        facts = discard_facts(sample)
        efficient, safe = conflict_options(sample, facts)
        rows.append(dict(key=key, sample=sample, facts=facts, label=label,
                         b0=baseline_decision(sample)["b0"]["discard"], maximum=sorted(efficient),
                         safe=sorted(safe), conflict=bool(efficient - safe)))
        if len(rows) % 200 == 0:
            baseline_shanten.cache_clear()
    return rows


def summarize(rows, choices):
    if len(rows) != len(choices):
        raise ValueError("predictions and decision points differ in count")
    result = Counter(n=len(rows))
    result["human_hits"] = sum(choice == row["label"] for row, choice in zip(rows, choices))
    result["b0_hits"] = sum(choice == row["b0"] for row, choice in zip(rows, choices))
    groups = ("dangerous_max", "safe_nonmax", "safe_max", "neither")
    counts = {group: 0 for group in groups}
    with_safe = counts.copy()
    without_safe = counts.copy()
    for row, choice in zip(rows, choices):
        if not row["conflict"]:
            continue
        efficient = choice in row["maximum"]
        safe = choice in row["safe"]
        group = groups[(2 if efficient else 1) if safe else (0 if efficient else 3)]
        counts[group] += 1
        (with_safe if row["safe"] else without_safe)[group] += 1
    return dict(result, conflict=dict(n=sum(counts.values()), all=counts,
                                      with_safe=with_safe, without_safe=without_safe))


def prompt_inputs(row, mode):
    from anyjev import Question

    sample = row["sample"]
    return (build_state(sample, row["facts"] if mode == "facts" else None),
            Question.choice(build_question_text(sample, mode == "facts"), sample["legal"], name="discard"))


def rendered_rotations(state, question, tokenizer):
    from anyjev.calibrate.permute import cyclic_shifts
    from anyjev.readout import build_prompt, render_chat, resolve_labels

    labels, _ = resolve_labels(tokenizer, question)
    return [
        render_chat(tokenizer, build_prompt(state, question, perm, labels=labels))
        for perm in cyclic_shifts(len(question.options))
    ]


def verify_original_prompts(rows, prefix, args):
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    manifest = json.loads(args.resume_manifest.read_text(encoding="utf-8"))
    legacy_path = Path(manifest["legacy_cohort"])
    if sha256(legacy_path) != manifest["legacy_cohort_sha256"]:
        raise ValueError("legacy cohort identity check failed")
    legacy = read_jsonl(legacy_path)
    if [row["key"] for row in legacy] != [row["key"] for row in rows]:
        raise ValueError("legacy and current cohort keys differ")
    for old, new in zip(legacy, rows):
        if old["sample"] != new["sample"]:
            raise ValueError(f"original input changed: {new['key']}")
    digest = hashlib.sha256()
    count = 0
    for old, new, record in zip(legacy, rows, prefix):
        legacy_prompts = rendered_rotations(*prompt_inputs(old, "original"), tokenizer)
        prompts = rendered_rotations(*prompt_inputs(new, "original"), tokenizer)
        if legacy_prompts != prompts:
            raise ValueError(f"legacy and current rendered prompts differ: {new['key']}")
        lengths = [len(tokenizer.encode(p, add_special_tokens=False)) for p in prompts]
        if max(lengths) != record["max_prompt_tokens"]:
            raise ValueError(f"original prompt token length differs: {new['key']}")
        for rendered in prompts:
            digest.update(json.dumps(rendered, ensure_ascii=False).encode("utf-8") + b"\n")
        count += len(prompts)
    return dict(prefix_rows=len(prefix), matched_rotations=count, rendered_prompt_sha256=digest.hexdigest())


def make_scorer(args):
    import torch
    from anyjev import Decider
    from anyjev.backends.hf import HFBackend
    from peft import PeftModel
    from transformers import AutoModelForCausalLM

    original = AutoModelForCausalLM.from_pretrained

    def load_adapter(name, *rest, **kwargs):
        model = original(name, *rest, **kwargs)
        return PeftModel.from_pretrained(model, args.adapter).merge_and_unload()

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA is required")
    AutoModelForCausalLM.from_pretrained = load_adapter
    try:
        backend = HFBackend(args.model, dtype="float16", batch_size=args.batch_size,
                            local_files_only=True, attn_implementation="sdpa", device_map={"": "cuda"})
    finally:
        AutoModelForCausalLM.from_pretrained = original
    if args.max_shared_shifts:
        score_shared = backend.score_shared

        def bounded_shared(groups, token_ids):
            # The KV cache grows with the number of simultaneously scored rotations.
            results = []
            for (prefix, suffixes), ids in zip(groups, token_ids):
                scores = []
                for start in range(0, len(suffixes), args.max_shared_shifts):
                    stop = start + args.max_shared_shifts
                    scores.extend(score_shared([(prefix, suffixes[start:stop])], [ids])[0])
                results.append(scores)
            return results

        backend.score_shared = bounded_shared
    decider = Decider(backend, level="L0", prior="none")
    tok = backend.tokenizer
    context = backend.model.config.max_position_embeddings
    def score(row, mode):
        state, question = prompt_inputs(row, mode)
        length = max(len(tok.encode(p, add_special_tokens=False))
                     for p in rendered_rotations(state, question, tok))
        if length > context:
            raise ValueError(f"input exceeds model context: {row['key']}")
        legal = row["sample"]["legal"]
        distribution = dict(decider.decide(state, [question])["discard"].distribution)
        if set(distribution) != set(legal):
            raise ValueError(f"readout changed legal candidates: {row['key']}")
        return dict(key=row["key"], choice=max(legal, key=distribution.__getitem__),
                    distribution=distribution, max_prompt_tokens=length)

    return score


def evaluate(rows, args, prefix=()):
    import torch

    score = make_scorer(args)
    stats = {}
    predictions = {}
    for mode in ("original", "facts"):
        started = time.monotonic()
        existing = prefix if mode == "original" else ()
        choices = [record["choice"] for record in existing]
        maxima = [record["max_prompt_tokens"] for record in existing]
        path = args.out / f"{mode}.jsonl"
        with path.open("x", encoding="utf-8") as stream:
            if existing:
                with args.prior_original.open(encoding="utf-8") as source:
                    stream.write(source.read())
                stream.flush()
            for row in rows[len(existing):]:
                record = score(row, mode)
                maxima.append(record["max_prompt_tokens"])
                choices.append(record["choice"])
                stream.write(json.dumps(record) + "\n")
                if len(choices) % 100 == 0:
                    stream.flush()
                    print(mode, len(choices), "elapsed seconds", round(time.monotonic() - started, 1), flush=True)
        validate_predictions(rows, read_jsonl(path))
        predictions[mode] = choices
        stats[mode] = dict(summarize(rows, choices), max_prompt_tokens=max(maxima),
                           above_training_640=sum(length > 640 for length in maxima),
                           reused_rows=len(existing),
                           elapsed_seconds=round(time.monotonic() - started, 1))
    stats["paired"] = dict(
        changed=sum(a != b for a, b in zip(*predictions.values())),
        gained=sum(a != r["label"] == b for r, a, b in zip(rows, *predictions.values())),
        lost=sum(b != r["label"] == a for r, a, b in zip(rows, *predictions.values())),
    )
    stats["peak_allocated_mib"] = round(torch.cuda.max_memory_allocated() / 2**20, 1)
    stats["peak_reserved_mib"] = round(torch.cuda.max_memory_reserved() / 2**20, 1)
    return stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--data", required=True, type=Path)
    prep.add_argument("--out", required=True, type=Path)
    run = sub.add_parser("evaluate")
    run.add_argument("--data", required=True, type=Path)
    run.add_argument("--out", required=True, type=Path)
    run.add_argument("--model", required=True)
    run.add_argument("--adapter", required=True)
    run.add_argument("--limit", type=int, default=0)
    run.add_argument("--batch-size", type=int, default=14)
    run.add_argument("--max-shared-shifts", type=int, default=0)
    run.add_argument("--prior-original", type=Path)
    run.add_argument("--resume-manifest", type=Path)
    run.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        rows = prepare(args.data)
        if len(rows) != 2800:
            raise ValueError(f"expected 2800 free-discard dev rows, got {len(rows)}")
        with args.out.open("x", encoding="utf-8") as stream:
            for row in rows:
                stream.write(json.dumps(row) + "\n")
        print(json.dumps({"b0": summarize(rows, [r["b0"] for r in rows]),
                          "human": summarize(rows, [r["label"] for r in rows])}, indent=2))
    else:
        rows = read_jsonl(args.data)
        if not args.limit and len(rows) != 2800:
            raise ValueError(f"expected 2800 paired dev rows, got {len(rows)}")
        if args.limit:
            rows = rows[:args.limit]
        if bool(args.prior_original) != bool(args.resume_manifest):
            parser.error("--prior-original and --resume-manifest must be supplied together")
        prefix = load_verified_prefix(rows, args) if args.prior_original else ()
        if args.verify_only and not prefix:
            parser.error("--verify-only requires a resume manifest and prefix")
        if prefix:
            verification = verify_original_prompts(rows, prefix, args)
            print(json.dumps(verification), flush=True)
        if args.verify_only:
            return
        args.out.mkdir(parents=True, exist_ok=False)
        if prefix:
            (args.out / "prefix-verification.json").write_text(
                json.dumps(verification, indent=2) + "\n", encoding="utf-8")
        stats = evaluate(rows, args, prefix)
        summary = json.dumps(stats, indent=2) + "\n"
        (args.out / "summary.json").write_text(summary, encoding="utf-8")
        print(summary, end="")


if __name__ == "__main__":
    main()
