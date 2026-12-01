#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""不落盘合并：在内存里把 LoRA adapter 合进底模，再用 AnyJev 的既有管线评测。

为什么需要它：`merge_lora.py` 要把 7.49 GiB 的 fp16 权重写回 `/homes`（网络文件系统），
实测有一次写了 73 分钟。数学上「合并后保存再从磁盘加载」与「内存里合并」是同一组权重，
所以这条路只省 I/O，不改数值。

做法：只把 `transformers.AutoModelForCausalLM.from_pretrained` 包一层——当请求的就是底模
时，加载完立刻挂上 adapter 并 `merge_and_unload()`。AnyJev 的 `HFBackend` 其它逻辑
（prompt 渲染、选项字母、softmax）完全不动，因此与 `bench_arms.py` 的数字应当逐位一致。

自检方式：对同一个 adapter 分别用本脚本与 `merge_lora.py`+`bench_arms.py` 跑一次，
比较两者的 `summary.md`。

用法（集群）：
    env HF_HOME=... /homes/lliel/jev/bin/python scripts/eval_with_adapter.py \
        --adapter runs/run-seed1 --data data/processed/dev-3000.jsonl --outdir runs/eval-seed1-mem
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> None:
    ap = argparse.ArgumentParser(description="内存合并 adapter 后跑 AnyJev 读出")
    ap.add_argument("--base", default="Qwen/Qwen3-4B")
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--arms", default="l0none")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()

    try:
        import transformers
        from peft import PeftModel
    except ImportError as exc:
        sys.exit(f"缺依赖：{exc}")

    orig = transformers.AutoModelForCausalLM.from_pretrained

    def patched(name, *rest, **kw):
        model = orig(name, *rest, **kw)
        if name == args.base:
            print(f"内存中挂载并合并 adapter：{args.adapter}", flush=True)
            model = PeftModel.from_pretrained(model, args.adapter)
            model = model.merge_and_unload()
            print("合并完成", flush=True)
        return model

    transformers.AutoModelForCausalLM.from_pretrained = patched

    import bench_arms  # 延迟导入：它内部会 from transformers import AutoModelForCausalLM

    sys.argv = [
        "bench_arms.py",
        "--data", args.data,
        "--arms", args.arms,
        "--model", args.base,
        "--outdir", args.outdir,
    ]
    if args.limit:
        sys.argv += ["--limit", str(args.limit)]
    bench_arms.main()


if __name__ == "__main__":
    main()
