#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把 LoRA adapter 合回 fp16 底模，存成一个普通模型目录。

为什么要合并：AnyJev 的 `HFBackend` 只接受模型名/路径（内部走
`AutoModelForCausalLM.from_pretrained`），接不了内存里的 PeftModel。合并成普通目录后，
评测侧完全复用既有管线（`bench_arms.py`），数字与 22.82% 那批同口径。
这也符合 `docs/model-and-training.md` U6 的说法：训练侧可以是低精度，**评测侧一律 fp16**。

默认在 CPU 上合并，避免和显存抢（底模 fp16 约 8 GB，卡上只剩 3 GB 余量）。

用法（集群）：
    env HF_HOME=/homes/lliel/hf /homes/lliel/jev/bin/python scripts/merge_lora.py \
        --adapter runs/run1 --out runs/run1-merged
"""

import argparse
import sys
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description="合并 LoRA adapter 到 fp16 底模")
    ap.add_argument("--base", default="Qwen/Qwen3-4B")
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    args = ap.parse_args()

    try:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        sys.exit(f"缺依赖：{exc}")

    print(f"加载底模 {args.base}（fp16，{args.device}）……")
    base = AutoModelForCausalLM.from_pretrained(
        args.base, torch_dtype=torch.float16, local_files_only=True
    )
    print(f"挂载 adapter {args.adapter} ……")
    model = PeftModel.from_pretrained(base, args.adapter)
    model = model.merge_and_unload()
    if args.device == "cuda":
        model = model.to("cuda")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"保存到 {out} ……")
    model.save_pretrained(str(out), safe_serialization=True)
    AutoTokenizer.from_pretrained(args.base, local_files_only=True).save_pretrained(str(out))

    size = sum(p.stat().st_size for p in out.glob("*.safetensors")) / 2**30
    print(f"完成：{out}（权重 {size:.2f} GiB）")


if __name__ == "__main__":
    main()
