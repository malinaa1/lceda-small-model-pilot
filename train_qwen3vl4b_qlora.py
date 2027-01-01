# -*- coding: utf-8 -*-
"""Qwen3-VL-4B 多任务 QLoRA 训练 + 同题训前/训后 greedy 对照（严格约束版）。

硬约束（不放宽）：
  - 底座 D:/MOD/text/artifacts/base_model_v4（Qwen3-VL-4B）
  - 4bit NF4 + double_quant，compute dtype bf16
  - LoRA r=8, lora_alpha=16, 仅挂 LLM 的 q_proj/k_proj/v_proj/o_proj
  - 冻结 ViT（显式遍历 visual/vision 参数 requires_grad=False）
  - max_len = 1280，仅对 assistant 消息 token 计算 loss（user/system/tool 全 -100）
  - 不使用 Windows 不支持的 expandable_segments，不夹 memory_fraction
  - 断点续训只走 safetensors + set_peft_model_state_dict（load_adapter 会让 Qwen3VL+4bit 爆激活显存）

用法：
  # 冒烟（先跑基线 6 条 + 5 个 optimizer step，验证显存与 loss 闭环）
  python train_qwen3vl4b_qlora.py --smoke
  # 正式训练（默认 200 optimizer steps，grad_accum=4，中途自动存 checkpoint）
  python train_qwen3vl4b_qlora.py --steps 200 --out artifacts/lceda_4b_mix_v1
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# 注意：Windows 下不可设 PYTORCH_CUDA_ALLOC_CONF=expandable_segments（不支持）

import torch

sys.path.insert(0, str(ROOT))
from actions.prompt_v4 import system_prompt_v4  # noqa: E402


def extract_sample_messages(row: dict) -> list[dict]:
    """统一把 messages 或 instruction/target 转成 chat messages（带对应 system）。"""
    if row.get("messages"):
        msgs = [m for m in row["messages"] if m.get("role") in ("system", "user", "assistant", "tool")]
        return msgs
    if "instruction" in row and "target" in row:
        ans = row["target"] if isinstance(row["target"], str) else json.dumps(
            row["target"], ensure_ascii=False, separators=(",", ":")
        )
        return [
            {"role": "system", "content": system_prompt_v4()},
            {"role": "user", "content": row["instruction"]},
            {"role": "assistant", "content": ans},
        ]
    raise ValueError("unsupported sample keys: " + str(list(row.keys())))


def encode_sample(processor, msgs: list[dict], max_len: int):
    """逐消息前缀严格对齐差分：仅 assistant 消息 token 计入 loss，其余全 -100。

    返回 (input_ids[1, L], labels[1, L]) 或 None（超长/前缀模板重排/无监督 token）。
    """
    tok = processor.tokenizer
    ids: list[int] = []
    labels: list[int] = []
    try:
        for i, m in enumerate(msgs):
            prefix_ids = list(tok.apply_chat_template(
                msgs[: i + 1], tokenize=True, add_generation_prompt=False
            ))
            if prefix_ids[:len(ids)] != ids:
                return None
            seg = prefix_ids[len(ids):]
            if m["role"] == "assistant":
                labels.extend(seg)
            else:
                labels.extend([-100] * len(seg))
            ids = prefix_ids
    except Exception:
        return None

    if len(ids) > max_len or len(ids) != len(labels):
        return None
    if all(l == -100 for l in labels):
        return None
    return torch.tensor([ids], dtype=torch.long), torch.tensor([labels], dtype=torch.long)


@torch.no_grad()
def eval_greedy(model, processor, val_items, device="cuda", max_new=160) -> list[dict]:
    model.eval()
    results = []
    for item in val_items:
        msgs = item["prompt_msgs"]
        try:
            prompt_str = processor.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
            enc = processor.tokenizer(prompt_str, return_tensors="pt", add_special_tokens=False).to(device)
            gen = model.generate(**enc, max_new_tokens=max_new, do_sample=False, use_cache=True, pad_token_id=processor.tokenizer.eos_token_id)
            raw = processor.tokenizer.decode(gen[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        except Exception as e:
            import traceback
            raw = f"<ERR {e} | {traceback.format_exc().splitlines()[-1]}>"
        # 指标：JSON 可解析率；若参考答案也是 JSON 对象/数组则看 parse 后类型或字段一致度
        gt_text = item["answer_text"].strip()
        def try_parse(t):
            t = t.strip()
            if t.startswith("```"):
                lines = t.split("\n")
                t = "\n".join(lines[1:-1] if len(lines) > 2 else lines)
            try:
                return json.loads(t)
            except Exception:
                a = min([p for p in [t.find("{"), t.find("[")] if p >= 0], default=-1)
                b = max(t.rfind("}"), t.rfind("]"))
                if a >= 0 and b > a:
                    try:
                        return json.loads(t[a:b + 1])
                    except Exception:
                        return None
                return None
        got_obj = try_parse(raw)
        gt_obj = try_parse(gt_text)
        parse_ok = got_obj is not None
        exact_or_field_ok = False
        if gt_obj is not None and got_obj is not None and type(gt_obj) is type(got_obj):
            if isinstance(gt_obj, dict):
                keys = list(gt_obj.keys())[:3]
                exact_or_field_ok = all(k in got_obj for k in keys)
            else:
                exact_or_field_ok = True
        results.append({
            "id": item["id"], "task_type": item["task_type"],
            "json_parse": parse_ok, "gt_is_json": gt_obj is not None,
            "struct_match": bool(exact_or_field_ok),
            "raw_head": raw[:220], "gt_head": gt_text[:180],
        })
    model.train()
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data/pcb_mix_4b_v1/train.jsonl"))
    ap.add_argument("--val", default=str(ROOT / "data/pcb_mix_4b_v1/val.jsonl"))
    ap.add_argument("--base", default=os.getenv("LCEDA_BASE", r"D:\MOD\text\artifacts\base_model_v4"))
    ap.add_argument("--out", default=str(ROOT / "artifacts/lceda_4b_mix_v1"))
    ap.add_argument("--steps", type=int, default=int(os.getenv("LCEDA_MAX_STEPS", "200")))
    ap.add_argument("--grad-accum", type=int, default=int(os.getenv("LCEDA_GRAD_ACCUM", "4")))
    ap.add_argument("--lr", type=float, default=float(os.getenv("LCEDA_LR", "1e-4")))
    ap.add_argument("--max-len", type=int, default=1280)
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    if args.smoke:
        args.steps = 5
        args.grad_accum = 2

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    from transformers import AutoConfig, AutoProcessor, BitsAndBytesConfig
    import transformers
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training

    cfg = AutoConfig.from_pretrained(args.base, trust_remote_code=True)
    assert cfg.model_type == "qwen3_vl", f"期望 Qwen3-VL，实际 {cfg.model_type}"
    cls = getattr(transformers, "Qwen3VLForConditionalGeneration")
    print(f"[init] 加载底座 {args.base} ({cls.__name__}) 4bit NF4 ...", flush=True)
    processor = AutoProcessor.from_pretrained(args.base, trust_remote_code=True)
    quant = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = cls.from_pretrained(
        args.base, quantization_config=quant, low_cpu_mem_usage=True,
        device_map={"": "cuda"}, attn_implementation="sdpa",
    )
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    lora = LoraConfig(
        r=8, lora_alpha=16, lora_dropout=0.05, bias="none",
        task_type="CAUSAL_LM", target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, lora)
    # 显式冻结 ViT
    frozen_vit = 0
    for name, p in model.named_parameters():
        if "visual" in name or "vision" in name or "merger" in name:
            if p.requires_grad:
                p.requires_grad = False
            frozen_vit += p.numel()
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    trainable = [p for p in model.parameters() if p.requires_grad]
    n_train = sum(p.numel() for p in trainable)
    assert n_train < 20_000_000, f"可训练参数异常偏大（可能 ViT 没冻住）：{n_train}"
    print(f"[init] 可训练参数={n_train:,} (r=8, q/k/v/o)，冻结视觉参数累计 {frozen_vit:,}", flush=True)

    # 读数据并 CPU 预编码（验证闭环 + 避免训练中重复 tokenize）
    def read_rows(p):
        return [json.loads(l) for l in Path(p).open(encoding="utf-8") if l.strip()]

    raw_train = read_rows(args.data)
    raw_val = read_rows(args.val)

    train_enc = []
    skipped_long = 0
    lens = []
    for r in raw_train:
        msgs = extract_sample_messages(r)
        enc = encode_sample(processor, msgs, args.max_len)
        if enc is None:
            skipped_long += 1
            continue
        ii, lb = enc
        lens.append(ii.shape[1])
        train_enc.append((r.get("id", ""), r.get("task_type", ""), ii, lb))
    print(f"[data] 训练有效样本 {len(train_enc)}/{len(raw_train)}（跳过超长/无监督 {skipped_long}），"
          f"token 长度 中位={sorted(lens)[len(lens)//2] if lens else 0} P90={sorted(lens)[int(len(lens)*0.9)] if lens else 0}", flush=True)

    # 验证集：取前 20 条（分层抽样来自 prep）
    val_items = []
    for r in raw_val[:20]:
        msgs = extract_sample_messages(r)
        # 去掉最后的 assistant 作为 prompt
        pm = msgs[:-1] if msgs and msgs[-1]["role"] == "assistant" else msgs
        ans = msgs[-1]["content"] if msgs and msgs[-1]["role"] == "assistant" else ""
        val_items.append({"id": r.get("id", ""), "task_type": r.get("task_type", ""), "prompt_msgs": pm, "answer_text": ans})

    # 1) 训前基线 greedy 对照
    print(f"[eval-base] 跑 {len(val_items)} 条训前基线 greedy ...", flush=True)
    base_eval = eval_greedy(model, processor, val_items)
    base_json = sum(1 for x in base_eval if x["gt_is_json"] and x["json_parse"]) / max(1, sum(1 for x in base_eval if x["gt_is_json"]))

    # 2) 正式/冒烟训练
    opt = torch.optim.AdamW(trainable, lr=args.lr, weight_decay=0.0)
    model.train()
    losses = []
    step = 0
    micro = 0
    opt.zero_grad(set_to_none=True)
    ckpt_every = 25 if not args.smoke else 5
    start_train = time.time()
    max_minutes = float(os.getenv("LCEDA_TRAIN_MAX_MINUTES", "0"))  # 0 = 不限时
    stop_reason = "max_steps"
    token_budget = int(os.getenv("LCEDA_TOKEN_BUDGET", "1800"))  # 每次 optimizer 更新累计的最大 token 预算

    # 长度排序后交错分组：按长度接近原则排 micro 顺序，再用 token 预算动态决定何时更新，
    # 避免连续 4 条 1250-token 长样本把激活和 caching pool 顶到 12GB+ 触发 WDDM 换页卡死。
    rng_g = random.Random(42)
    sorted_idx = sorted(range(len(train_enc)), key=lambda i: train_enc[i][2].shape[1])
    groups = []
    for k in range(0, len(sorted_idx), 24):
        chunk = sorted_idx[k:k + 24]
        rng_g.shuffle(chunk)
        groups.append(chunk)
    rng_g.shuffle(groups)
    order = [i for g in groups for i in g]

    def flush_opt(n_micro: int):
        if n_micro <= 0:
            return
        # 将梯度累加值除以本批 micro 条数，得到准确的 micro-batch 平均梯度
        with torch.no_grad():
            for p in trainable:
                if p.grad is not None:
                    p.grad.div_(float(n_micro))
        torch.nn.utils.clip_grad_norm_(trainable, max_norm=1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)

    while step < args.steps:
        if max_minutes > 0 and (time.time() - start_train) / 60.0 > max_minutes:
            stop_reason = f"time_limit_{max_minutes}min"
            break
        did_opt = False
        batch_tokens = 0
        batch_micro = 0
        for idx in order:
            _, _, ii_cpu, lb_cpu = train_enc[idx]
            # 若本条加进去超预算且本批已有样本，先提交本批（保证每个更新步 token 量稳定在 ~token_budget）
            if batch_tokens > 0 and (batch_tokens + ii_cpu.shape[1]) > token_budget:
                flush_opt(batch_micro)
                step += 1
                did_opt = True
                batch_tokens = 0
                batch_micro = 0
                if torch.cuda.memory_reserved() > 8.5 * 1024 ** 3:
                    torch.cuda.empty_cache()
                avg10 = sum(losses[-10:]) / min(10, len(losses))
                alloc_mb = torch.cuda.max_memory_allocated() / 1024 / 1024
                res_mb = torch.cuda.memory_reserved() / 1024 / 1024
                el = time.time() - start_train
                rec = {"step": step, "micro": micro, "loss": round(float(losses[-1]), 4),
                       "avg10_loss": round(avg10, 4), "alloc_mb": round(alloc_mb, 1),
                       "reserved_mb": round(res_mb, 1), "elapsedSec": round(el, 1),
                       "ts": time.strftime("%H:%M:%S")}
                with (out_dir / "loss.jsonl").open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec) + "\n")
                if step % 5 == 0 or step == 1:
                    print(f"[train] {rec}", flush=True)
                if step % ckpt_every == 0:
                    ck = out_dir / f"ckpt_step_{step}"
                    ck.mkdir(parents=True, exist_ok=True)
                    model.save_pretrained(str(ck))
                    print(f"[ckpt] saved {ck}", flush=True)
                if step >= args.steps:
                    break

            ii, lb = ii_cpu.to("cuda"), lb_cpu.to("cuda")
            out = model(input_ids=ii, labels=lb, use_cache=False)
            loss = out.loss
            if not math.isfinite(float(loss)):
                raise RuntimeError(f"非有限 loss: {loss}")
            loss.backward()
            losses.append(float(loss.detach()))
            batch_tokens += ii.shape[1]
            batch_micro += 1
            micro += 1
            del out, loss, ii, lb
        if step < args.steps and batch_micro > 0:
            flush_opt(batch_micro)
            opt.zero_grad(set_to_none=True)
            step += 1
        elif batch_micro == 0 and not did_opt:
            stop_reason = "dataset_exhausted"
            break

    # 保存最终 adapter
    model.save_pretrained(str(out_dir))
    processor.save_pretrained(str(out_dir))
    (out_dir / "training_meta.json").write_text(json.dumps({
        "base_model": args.base, "r": 8, "lora_alpha": 16, "max_len": args.max_len,
        "quant": "4bit NF4 double_quant bf16", "frozen_vit": True,
        "target_modules": ["q_proj", "k_proj", "v_proj", "o_proj"],
        "optimizer_steps_done": step, "micro_samples_done": micro,
        "trainable_params": n_train, "stop_reason": stop_reason,
        "peak_alloc_mb": round(torch.cuda.max_memory_allocated() / 1024 / 1024, 1),
        "peak_reserved_mb": round(torch.cuda.max_memory_reserved() / 1024 / 1024, 1),
        "train_minutes": round((time.time() - start_train) / 60, 2),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # 3) 训后同题 greedy 对照
    model.eval()
    torch.cuda.empty_cache()
    after_eval = eval_greedy(model, processor, val_items)
    base_hit = sum(1 for x in base_eval if x["gt_is_json"] and x["json_parse"])
    after_hit = sum(1 for x in after_eval if x["gt_is_json"] and x["json_parse"])
    gt_json_cnt = sum(1 for x in base_eval if x["gt_is_json"])

    report = {
        "finishedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "smoke" if args.smoke else "formal",
        "outDir": str(out_dir),
        "config": {"r": 8, "max_len": args.max_len, "quant": "4bit NF4", "frozen_vit": True, "lr": args.lr, "grad_accum": args.grad_accum},
        "samples": {"train_used": len(train_enc), "skipped_long": skipped_long},
        "steps": {"done": step, "target": args.steps, "micro": micro, "stopReason": stop_reason},
        "loss": {"first10_avg": round(sum(losses[:10]) / min(10, len(losses)), 4) if losses else None,
                 "last10_avg": round(sum(losses[-10:]) / min(10, len(losses)), 4) if losses else None},
        "gpuMemory": {"peakAllocMB": round(torch.cuda.max_memory_allocated() / 1024 / 1024, 1),
                      "peakReservedMB": round(torch.cuda.max_memory_reserved() / 1024 / 1024, 1)},
        "greedyCompare": {
            "gtJsonCount": gt_json_cnt, "evalTotal": len(val_items),
            "baseJsonParseOk": base_hit, "afterJsonParseOk": after_hit,
            "baseDetail": base_eval, "afterDetail": after_eval,
        },
        "wallMinutesTotal": round((time.time() - t0) / 60, 2),
    }
    rep_path = ROOT / "runs" / ("4b_mix_v1_smoke_report.json" if args.smoke else f"{Path(args.out).name}_train_report.json")
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[done] report={rep_path} base_json_ok={base_hit}/{gt_json_cnt} after_json_ok={after_hit}/{gt_json_cnt} "
          f"peak_reserved={report['gpuMemory']['peakReservedMB']}MB", flush=True)


if __name__ == "__main__":
    main()
