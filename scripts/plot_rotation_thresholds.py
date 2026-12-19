#!/usr/bin/env python3
"""Plot adaptive-rotation threshold trade-offs from a supplied aggregate JSON."""
import argparse
import json
from pathlib import Path
import matplotlib.pyplot as plt

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSON with curves.{A,G2} threshold summaries")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    data = json.loads(args.input.read_text(encoding="utf-8"))["curves"]
    fig, ax = plt.subplots(figsize=(8, 5.4), layout="constrained")
    for name, color, offset in [("A", "#2863a8", -14), ("G2", "#df762c", 12)]:
        points = sorted(data[name].items(), key=lambda item: item[1]["validation_mean_rounds"])
        x = [p[1]["validation_mean_rounds"] for p in points]
        y = [100 * p[1]["validation_full_agreement"] for p in points]
        ax.plot(x, y, marker="o", color=color, label=name)
        for (target, _), px, py in zip(points, x, y):
            ax.annotate(f"{100 * float(target):g}%", (px, py), xytext=(0, offset),
                        textcoords="offset points", ha="center",
                        va="top" if offset < 0 else "bottom", color=color, fontsize=9)
    ax.set(xlabel="Mean rotations per decision", ylabel="Agreement with full rotation (%)",
           title="Threshold curves on development validation set (exploratory)")
    ax.grid(alpha=.2)
    ax.legend(frameon=False, loc="lower right")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.output, dpi=220)

if __name__ == "__main__":
    main()
