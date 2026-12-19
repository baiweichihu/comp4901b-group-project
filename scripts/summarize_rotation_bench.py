#!/usr/bin/env python3
"""Summarize interleaved adaptive-rotation benchmark records."""

import argparse
import hashlib
import json
import random
from pathlib import Path

import numpy as np

POLICIES = ("all_K", "fixed_2", "fixed_4", "A99", "G2_99", "G2_98")
METRICS = ("human_hit", "full_agreement", "mean_rotations", "early_stop_rate_K_gt_2")
PAIRED_METRICS = ("human_hit", "full_agreement", "mean_rotations")


def percentile_interval(values):
    ordered = sorted(values)
    return [ordered[int(0.025 * (len(ordered) - 1))],
            ordered[int(0.975 * (len(ordered) - 1))]]


def summarize(args):
    records = [json.loads(line) for line in args.input.read_text().splitlines() if line.strip()]
    expected_keys = {(repeat, batch, policy)
                     for repeat in range(args.repeats)
                     for batch in range(args.expected_batches)
                     for policy in POLICIES}
    batch_keys = [(row["repeat"], row["batch_index"], row["policy"]) for row in records]
    if len(batch_keys) != len(set(batch_keys)):
        raise ValueError("duplicate (repeat, batch_index, policy) keys")
    if set(batch_keys) != expected_keys:
        raise ValueError("batch keys do not match the expected repeat/batch/policy grid")

    observations = {policy: {} for policy in POLICIES}
    batch_times = {policy: [] for policy in POLICIES}
    elapsed = {policy: 0.0 for policy in POLICIES}
    state_counts = {policy: 0 for policy in POLICIES}
    peak_memory = {policy: 0 for policy in POLICIES}

    for batch in records:
        policy = batch["policy"]
        predictions = batch["predictions"]
        if batch["rows"] != len(predictions):
            raise ValueError("batch row count differs from prediction count")
        batch_times[policy].append(batch["elapsed_seconds"])
        elapsed[policy] += batch["elapsed_seconds"]
        state_counts[policy] += batch["rows"]
        peak_memory[policy] = max(peak_memory[policy], batch["peak_memory_allocated_bytes"])
        for prediction in predictions:
            game_id = prediction["game_id"]
            repeat = batch["repeat"]
            slot = observations[policy].setdefault(game_id, {})
            if repeat in slot:
                raise ValueError(f"duplicate prediction for {policy}/{game_id}/repeat={repeat}")
            slot[repeat] = prediction

    expected_ids = None
    for policy in POLICIES:
        game_ids = set(observations[policy])
        if expected_ids is None:
            expected_ids = game_ids
        if game_ids != expected_ids or len(game_ids) != args.expected_games:
            raise ValueError(f"{policy}: unexpected set or count of game IDs")
        for game_id, per_repeat in observations[policy].items():
            if set(per_repeat) != set(range(args.repeats)):
                raise ValueError(f"{policy}/{game_id}: missing repeat")

    full_choices = {
        game_id: {repeat: prediction["choice"] for repeat, prediction in per_repeat.items()}
        for game_id, per_repeat in observations["all_K"].items()
    }
    game_values = {policy: {} for policy in POLICIES}
    for policy in POLICIES:
        for game_id, per_repeat in observations[policy].items():
            predictions = list(per_repeat.values())
            game_values[policy][game_id] = (
                sum(int(row["human_hit"]) for row in predictions) / args.repeats,
                sum(int(row["choice"] == full_choices[game_id][repeat])
                    for repeat, row in per_repeat.items()) / args.repeats,
                sum(row["rotations"] for row in predictions) / args.repeats,
                sum(int(row["k"] > 2 and row["rotations"] == 2)
                    for row in predictions) / args.repeats,
                sum(int(row["k"] > 2) for row in predictions) / args.repeats,
            )

    game_ids = sorted(expected_ids)
    rng = random.Random(args.seed)
    bootstrap = {policy: {metric: [] for metric in METRICS} for policy in POLICIES}
    paired_bootstrap = {policy: {metric: [] for metric in PAIRED_METRICS}
                        for policy in POLICIES}
    for _ in range(args.bootstrap_reps):
        sampled_ids = [game_ids[rng.randrange(len(game_ids))] for _ in game_ids]
        for policy in POLICIES:
            values = [game_values[policy][game_id] for game_id in sampled_ids]
            baseline = [game_values["all_K"][game_id] for game_id in sampled_ids]
            for index, metric in enumerate(METRICS[:3]):
                bootstrap[policy][metric].append(float(np.mean([value[index] for value in values])))
            eligible = sum(value[4] for value in values)
            stopped = sum(value[3] for value in values)
            bootstrap[policy]["early_stop_rate_K_gt_2"].append(
                stopped / eligible if eligible else 0.0)
            for index, metric in enumerate(PAIRED_METRICS):
                paired_bootstrap[policy][metric].append(
                    float(np.mean([value[index] - base[index]
                                   for value, base in zip(values, baseline)])))

    output = {
        "status": "complete",
        "input_sha256": hashlib.sha256(args.input.read_bytes()).hexdigest(),
        "repeats": args.repeats,
        "batches_per_repeat": args.expected_batches,
        "rows_per_repeat": args.expected_games,
        "unique_game_ids": len(game_ids),
        "batch_keys_unique": True,
        "one_row_per_game_per_repeat_per_arm": True,
        "bootstrap_game_seed": args.seed,
        "bootstrap_reps": args.bootstrap_reps,
        "policies": {},
    }
    for policy in POLICIES:
        predictions = [prediction for batch in records if batch["policy"] == policy
                       for prediction in batch["predictions"]]
        response_times = [batch["elapsed_seconds"] for batch in records
                          if batch["policy"] == policy for _ in batch["predictions"]]
        eligible = sum(int(row["k"] > 2) for row in predictions)
        stopped = sum(int(row["k"] > 2 and row["rotations"] == 2) for row in predictions)
        entry = {
            "human_hits": sum(int(row["human_hit"]) for row in predictions),
            "human_hit": float(np.mean([int(row["human_hit"]) for row in predictions])),
            "full_K_agreement": float(np.mean([
                int(row["choice"] == full_choices[row["game_id"]][batch["repeat"]])
                for batch in records if batch["policy"] == policy
                for row in batch["predictions"]])),
            "mean_rotations": float(np.mean([row["rotations"] for row in predictions])),
            "early_stop_rate_K_gt_2": stopped / eligible if eligible else None,
            "synchronized_end_to_end_states_per_second": (
                state_counts[policy] / elapsed[policy] if elapsed[policy] else None),
            "batch_response_mean_ms": float(np.mean(batch_times[policy])) * 1000,
            "batch_response_p95_ms": float(np.quantile(batch_times[policy], 0.95)) * 1000,
            "state_weighted_batch_response_mean_ms": float(np.mean(response_times)) * 1000,
            "state_weighted_batch_response_p95_ms": float(np.quantile(response_times, 0.95)) * 1000,
            "peak_allocated_bytes": peak_memory[policy],
            "paired_game_cluster_95ci": {
                metric: percentile_interval(bootstrap[policy][metric]) for metric in METRICS},
            "paired_difference_vs_all_K_95ci": {
                metric: percentile_interval(paired_bootstrap[policy][metric])
                for metric in PAIRED_METRICS},
        }
        output["policies"][policy] = entry

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--expected-batches", type=int, default=125)
    parser.add_argument("--expected-games", type=int, default=2000)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--bootstrap-reps", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20261219)
    args = parser.parse_args()
    summary = summarize(args)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
