#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""LoRA 小样本训练：给定局面 prompt，预测该打的那张牌对应的字母 token。

与读取层严格对齐（这是本项目的关键约束）：
- prompt 用 **anyjev 自己的** `build_prompt` + `_render` 渲染，与 `anyjev_readout.py` /
  `measure_tokens.py` 走同一条代码路径，选项顺序与字母分配完全一致；
- 监督信号只有**最后一个位置**上的一个 token（答案字母）。不做生成式 SFT，
  因为评测读的就是「在这个位置上下一个 token 的分布」（`docs/model-and-training.md` D3）。
  答案字母已验证是单 token（`scripts/measure_tokens.py`）。

显存吃紧的处理：把 inner transformer 与 lm_head 拆开调用，只在最后一个位置算 logits，
避免 (batch × seq × 151936) 的完整 logits 张量（4×640×151936 约 0.8 GB）。

数据泄漏：`--exclude` 传评测集文件，按 (game_id, kyoku_index, seat, disc_seq) 剔除。
训练数据应当是 dev-5000 剔掉 dev-3000 那些点。

用法（集群）：
    python scripts/train_lora.py \
      --data data/processed/dev-3000.jsonl --limit 200 --epochs 1 \
      --batch 1 --grad-accum 8 --out-dir runs/smoke
"""

import argparse
import gzip
import hashlib
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from anyjev_readout import build_question_text, build_state  # noqa: E402
from discard_facts import discard_facts  # noqa: E402


def sample_key(s: dict) -> tuple:
    return (s["game_id"], s["kyoku_index"], s["input"]["self"], s["meta"]["disc_seq"])


def build_examples(samples, tokenizer, Question, build_prompt, render, answer_labels, max_len,
                   weights=None, with_facts=False, match_inputs=False):
    """把样本渲染成 (prompt_token_ids, 答案 token id)。

    weights：可选 {sample_key: 难度权重}。命中即写进 ex["w"]，未命中记 1.0。
    """
    ex = []
    skipped = {"answer_not_single_token": 0, "label_not_in_legal": 0, "too_long": 0}
    n_missed = 0
    for s in samples:
        q = Question.choice(build_question_text(s, with_facts), s["legal"], name="discard")
        labels = answer_labels(q)
        label = s["label"]
        label_type = label[:-1] if label.endswith("r") else label
        if label_type not in q.options:
            skipped["label_not_in_legal"] += 1
            continue
        want = labels[q.options.index(label_type)]
        ans_ids = tokenizer(want, add_special_tokens=False)["input_ids"]
        if len(ans_ids) != 1:
            skipped["answer_not_single_token"] += 1
            continue
        facts = discard_facts(s) if with_facts or match_inputs else None

        def prompt_ids(include_facts):
            question = Question.choice(build_question_text(s, include_facts), s["legal"], name="discard")
            state = build_state(s, facts if include_facts else None)
            spec = build_prompt(state, question, list(range(len(labels))), labels=labels)
            prompt = render(tokenizer, spec.system, spec.user)
            return tokenizer(prompt, add_special_tokens=False)["input_ids"]

        ids = prompt_ids(with_facts)
        if len(ids) > max_len or (match_inputs and len(prompt_ids(not with_facts)) > max_len):
            skipped["too_long"] += 1
            continue
        w = 1.0
        if weights:
            w = weights.get(sample_key(s))
            if w is None:
                n_missed += 1
                w = 1.0
        example = {"ids": ids, "ans": ans_ids[0], "w": w}
        if match_inputs:
            example["key"] = sample_key(s)
        ex.append(example)
    if weights and n_missed:
        print(f"警告：{n_missed} 条样本没找到难度权重，按 1.0 处理")
    return ex, skipped


def load_difficulty_weights(path: str, alpha: float) -> dict:
    """从参照分布算每条样本的难度权重。

    归一化熵越低（参照越确定）→ 权重越大；越模糊 → 权重越小。
        w_raw = 1 + alpha * (1 - H / log2(n_legal))
    再整体除以均值，使 mean(w) = 1，整体损失尺度不变（不改变 lr 的语义）。
    键与 sample_key 一致：(game_id, kyoku_index, seat, turn)，其中 turn 即 meta.disc_seq。
    """
    raw = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            probs = [p for p in r["probs"] if p > 0]
            n = len(probs)
            if n < 2:
                continue
            h = -sum(p * math.log2(p) for p in probs)
            h_norm = min(1.0, h / math.log2(n))
            raw[(r["game_id"], r["kyoku_index"], r["seat"], r.get("turn"))] = (
                1.0 + alpha * (1.0 - h_norm)
            )
    if not raw:
        sys.exit(f"参照文件里没有可用点：{path}")
    mean = sum(raw.values()) / len(raw)
    out = {k: v / mean for k, v in raw.items()}
    vals = sorted(out.values())
    print(f"难度权重：{len(out)} 点，alpha={alpha}，归一化后 "
          f"min {vals[0]:.3f} / 中位 {vals[len(vals) // 2]:.3f} / max {vals[-1]:.3f}，均值 1.0")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="LoRA 小样本训练")
    ap.add_argument("--data", required=True)
    ap.add_argument("--exclude", default="", help="评测集 JSONL，按主键剔除（防泄漏）")
    ap.add_argument("--limit", type=int, default=0, help="最多用多少条（剔除之后计数）")
    ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--max-len", type=int, default=640)
    ap.add_argument("--facts", action="store_true")
    ap.add_argument("--match-inputs", action="store_true", help="Keep only rows fitting both prompt variants")
    ap.add_argument("--init-adapter", help="Continue from saved LoRA weights with a fresh optimizer")
    ap.add_argument("--rank", type=int, default=8)
    ap.add_argument("--alpha", type=int, default=16)
    ap.add_argument("--dropout", type=float, default=0.05)
    ap.add_argument("--model", default="Qwen/Qwen3-4B")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log-every", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--no-checkpointing", action="store_true")
    ap.add_argument(
        "--weight-from",
        default="",
        help="参照 JSONL（mortal_reference.py 输出）。给了就按参照分布的熵给每条样本加权："
             "参照越确定（熵越低）权重越大。不给则所有样本权重为 1（原行为）。",
    )
    ap.add_argument(
        "--weight-alpha", type=float, default=1.0,
        help="权重强度：w = 1 + alpha*(1 - 归一化熵)，再整体除以均值使 mean(w)=1（不改 lr 语义）",
    )
    args = ap.parse_args()

    try:
        import torch
        import torch.nn.functional as F
        from anyjev import Question
        from anyjev.readout import _render, answer_labels, build_prompt
        from peft import LoraConfig, PeftModel, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except ImportError as exc:
        sys.exit(f"缺依赖：{exc}")

    torch.manual_seed(args.seed)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # ---------- 数据 ----------
    exclude = set()
    if args.exclude:
        with open(args.exclude, encoding="utf-8") as fh:
            for line in fh:
                exclude.add(sample_key(json.loads(line)))
        print(f"排除评测点：{len(exclude)} 个")

    samples = []
    n_seen = n_excluded = 0
    opener = gzip.open if str(args.data).endswith(".gz") else open
    with opener(args.data, "rt", encoding="utf-8") as fh:
        for line in fh:
            s = json.loads(line)
            n_seen += 1
            if exclude and sample_key(s) in exclude:
                n_excluded += 1
                continue
            samples.append(s)
            if args.limit and len(samples) >= args.limit:
                break
    print(f"读入 {n_seen} 行，剔除 {n_excluded}，训练用 {len(samples)} 条")

    tokenizer = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
    weight_map = load_difficulty_weights(args.weight_from, args.weight_alpha) if args.weight_from else None
    examples, skipped = build_examples(
        samples, tokenizer, Question, build_prompt, _render, answer_labels, args.max_len,
        weights=weight_map, with_facts=args.facts, match_inputs=args.match_inputs,
    )
    print(f"可用样本 {len(examples)}（跳过：{skipped}）")
    if not examples:
        sys.exit("没有可用样本")
    sample_digest = hashlib.sha256()
    if args.match_inputs:
        for example in examples:
            sample_digest.update((json.dumps(example["key"], separators=(",", ":")) + "\n").encode())
    lens = sorted(len(e["ids"]) for e in examples)
    print(f"prompt token 数：中位 {lens[len(lens) // 2]}  max {lens[-1]}")

    # ---------- 模型 ----------
    print(f"加载 {args.model}（fp16）……")
    model = AutoModelForCausalLM.from_pretrained(
        args.model, torch_dtype=torch.float16, local_files_only=True
    )
    model.config.use_cache = False
    if not args.no_checkpointing:
        model.gradient_checkpointing_enable()
        if hasattr(model, "enable_input_require_grads"):
            model.enable_input_require_grads()

    if args.init_adapter:
        model = PeftModel.from_pretrained(model, args.init_adapter, is_trainable=True)
    else:
        lora_cfg = LoraConfig(
            r=args.rank,
            lora_alpha=args.alpha,
            lora_dropout=args.dropout,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj",
                            "gate_proj", "up_proj", "down_proj"],
        )
        model = get_peft_model(model, lora_cfg)
    model.to("cuda")
    trainable = [p for p in model.parameters() if p.requires_grad]
    n_train = sum(p.numel() for p in trainable)
    print(f"可训练参数：{n_train/1e6:.2f} M")
    model.train()

    # LoRA 走 peft 包装，取内层 HF 模型以便拆开调用（只在末位算 logits）
    hf = model.base_model.model
    optimizer = torch.optim.AdamW(trainable, lr=args.lr)
    try:
        scaler = torch.amp.GradScaler("cuda")
    except (AttributeError, TypeError):  # 老版本 torch
        scaler = torch.cuda.amp.GradScaler()

    # ---------- 训练 ----------
    steps_per_epoch = math.ceil(len(examples) / (args.batch * args.grad_accum))
    total_steps = max(1, int(steps_per_epoch * args.epochs))
    print(f"每 epoch {steps_per_epoch} 步（batch {args.batch} × accum {args.grad_accum}），"
          f"共 {total_steps} 步")

    torch.manual_seed(args.seed)
    step = 0
    losses = []
    started = time.time()
    token_count = 0

    for _epoch in range(math.ceil(args.epochs)):
        perm = torch.randperm(len(examples)).tolist()
        for i in range(0, len(perm), args.batch * args.grad_accum):
            if step >= total_steps:
                break
            micro = [examples[j] for j in perm[i: i + args.batch * args.grad_accum]]
            optimizer.zero_grad(set_to_none=True)
            group_loss = 0.0
            for b in range(0, len(micro), args.batch):
                chunk = micro[b: b + args.batch]
                maxlen = max(len(e["ids"]) for e in chunk)
                ids = torch.zeros(len(chunk), maxlen, dtype=torch.long)
                attn = torch.zeros(len(chunk), maxlen, dtype=torch.long)
                for r, e in enumerate(chunk):
                    ids[r, : len(e["ids"])] = torch.tensor(e["ids"])
                    attn[r, : len(e["ids"])] = 1
                last = attn.sum(1) - 1
                ids = ids.cuda(non_blocking=True)
                attn = attn.cuda(non_blocking=True)
                last = last.cuda()
                ans = torch.tensor([e["ans"] for e in chunk], dtype=torch.long).cuda()
                token_count += int(attn.sum().item())

                out = hf.model(input_ids=ids, attention_mask=attn)
                h_last = out.last_hidden_state[torch.arange(len(chunk)), last]
                logits = hf.lm_head(h_last).float()
                if weight_map:
                    # 按样本数平均（不是除以 w.sum()）：batch=1 时 loss = w*ce，权重才真正生效。
                    # w 的均值已归一化为 1，所以整体损失尺度与不加权时一致，lr 语义不变。
                    w = torch.tensor([e["w"] for e in chunk], dtype=torch.float32).cuda()
                    ce = F.cross_entropy(logits, ans, reduction="none")
                    loss = (ce * w).sum() / len(chunk)
                else:
                    loss = F.cross_entropy(logits, ans)
                scaler.scale(loss / args.grad_accum).backward()
                group_loss += loss.item()

            scaler.step(optimizer)
            scaler.update()
            losses.append(group_loss / max(1, math.ceil(len(micro) / args.batch)))
            step += 1

            if step % args.log_every == 0 or step == 1:
                el = time.time() - started
                recent = losses[-args.log_every:]
                print(
                    f"step {step}/{total_steps}  loss {sum(recent)/len(recent):.4f}  "
                    f"已用 {el/60:.1f} min  峰值显存 {torch.cuda.max_memory_allocated()/2**30:.2f} GiB",
                    flush=True,
                )

    el = time.time() - started
    print(f"\n完成 {step} 步，耗时 {el/60:.1f} min，{token_count/el:.0f} token/s")
    print(f"loss 首 5 步均值 {sum(losses[:5])/min(5, len(losses)):.4f}，"
          f"末 5 步均值 {sum(losses[-5:])/min(5, len(losses)):.4f}")
    print(f"峰值显存 {torch.cuda.max_memory_allocated()/2**30:.2f} GiB")

    model.save_pretrained(str(out_dir))
    tokenizer.save_pretrained(str(out_dir))
    with (out_dir / "train_log.json").open("w", encoding="utf-8") as fh:
        json.dump(
            {
                "args": vars(args),
                "n_examples": len(examples),
                "sample_key_sha256": sample_digest.hexdigest() if args.match_inputs else None,
                "skipped": skipped,
                "steps": step,
                "seconds": el,
                "losses": losses,
                "peak_gib": torch.cuda.max_memory_allocated() / 2**30,
            },
            fh,
            ensure_ascii=False,
            indent=2,
        )
    print(f"adapter 与日志写到 {out_dir}")


if __name__ == "__main__":
    main()
