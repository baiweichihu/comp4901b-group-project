#!/usr/bin/env python3
"""Estimate evaluation time from measured decision-point throughput."""

import argparse
import json
import math
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate test evaluation cost")
    parser.add_argument("--decision-points", type=int, required=True)
    parser.add_argument("--seconds-per-point", type=float, required=True)
    parser.add_argument(
        "--passes", type=int, default=1,
        help="Number of model passes over the same points, excluding baselines",
    )
    parser.add_argument("--overhead-minutes", type=float, default=0.0)
    parser.add_argument("--session-hours", type=float, default=12.0)
    parser.add_argument("--out", default="")
    args = parser.parse_args()

    if args.decision_points < 0:
        parser.error("--decision-points must be non-negative")
    if args.seconds_per_point <= 0:
        parser.error("--seconds-per-point must be positive")
    if args.passes <= 0:
        parser.error("--passes must be positive")
    if args.session_hours <= 0:
        parser.error("--session-hours must be positive")

    inference_seconds = (
        args.decision_points * args.seconds_per_point * args.passes
    )
    total_seconds = inference_seconds + args.overhead_minutes * 60
    result = {
        "decision_points": args.decision_points,
        "seconds_per_point": args.seconds_per_point,
        "passes": args.passes,
        "overhead_minutes": args.overhead_minutes,
        "inference_hours": inference_seconds / 3600,
        "total_hours": total_seconds / 3600,
        "sessions_at_limit": math.ceil(total_seconds / (args.session_hours * 3600)),
        "session_hours": args.session_hours,
    }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out:
        output = Path(args.out)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
