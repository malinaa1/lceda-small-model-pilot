"""多轮 AGENT SFT 训练器（Qwen3-VL-4B，QLoRA 4bit NF4，loss 只算 assistant 段）。

自我对抗后对齐 train_lceda_v4.py 在 RTX 4060 Laptop 8G 上已实测稳定的细节：
1. 必须 prepare_model_for_kbit_training + 梯度检查点；否则 4bit 反传激活全量保留会 OOM。
2. micro-batch=1 逐样本反传 + grad_accum 累积：Qwen 词表 151k，seq=1280 的 fp32 logits 单样本约 780MB，
   若把多条拼成 [B, L] 一起 forward，logits 直接 2~4GB 必炸 8G 显存。所以逐条前向/反传，每 grad_accum 步更新一次。
3. Qwen3-VL 模板不支持 {% generation %}（return_assistant_tokens_mask 全 0），故用前缀 chat template
   定位每段 assistant 的 token 区间 [s:e)，区间外 labels 全 -100。
4. 超长（> max_len，默认 1280）样本直接丢弃不截断：半截 JSON 动作/截断 tool 结果会教坏输出格式。
5. 续训/合并多阶段 adapter 时绝不用 model.load_adapter()（实测会触发非 checkpoint 全量激活 OOM），
   一律新建 LoRA 后用 safetensors load_file + set_peft_model_state_dict 灌权重。
6. 带 images 的 VLM 样本默认跳过（纯文本编码器没有 pixel_values，强算 labels 会错位）。

用法：
  # Stage 1：纯文本多任务（KNOW/TEMPLATE/EDGE）
  python train_lceda_agent.py --data data/sft_v5/train.jsonl --task-filter KNOW,TEMPLATE,EDGE \
      --out-dir runs/stage1_sft --r 8 --alpha 16 --epochs 2
  # Stage 2：AGENT 真实闭环轨迹 + 10% Stage1 文本回放防遗忘
  python train_lceda_agent.py --data data/traj_v2.jsonl --mix data/sft_v5/train.jsonl --mix-ratio 0.1 \
      --task-filter AGENT,KNOW,TEMPLATE --out-dir runs/stage2_agent --r 8 --alpha 16 --epochs 3 \
      --init-adapter runs/stage1_sft
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent
BASE_MODEL = Path(os.getenv("LCEDA_BASE", r"D:\MOD\text\artifacts\base_model_v4"))
LORA_MODULES = ["q_proj", "k_proj", "v_proj", "o_proj"]


def encode_multiturn(tok, messages: list[dict], max_len: int):
    """逐段对齐前缀 token 数，给 assistant 段（含 <|im_end|>）打 loss，其余 -100；超长返回 None。

    注意模板每条消息以 <|im_end|>\\n 结尾，因此维护“已消费到 <|im_end|>\\n（含换行）”的前缀 token，
    每段 assistant 的 loss 区间 = [len(s_prompt_ids), len(s_prompt_ids)+len(seg_ids))，
    最后与完整 apply_chat_template 的分词结果做一次全长核对，不一致直接丢弃，绝不错位训练。
    """
    full_text = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    full_ids = tok(full_text, add_special_tokens=False)["input_ids"]
    labels = [-100] * len(full_ids)
    prefix_msgs: list[dict] = []
    search_from = 0
    ok_any = False
    for m in messages:
        if m.get("role") == "assistant":
            s_prompt = tok.apply_chat_template(prefix_msgs, tokenize=False, add_generation_prompt=True)
            full_s = tok.apply_chat_template(prefix_msgs + [m], tokenize=False, add_generation_prompt=False)
            if not full_s.startswith(s_prompt):
                return None
            seg_str = full_s[len(s_prompt):]
            idx = seg_str.find("<|im_end|>")
            if idx < 0:
                return None
            seg_str = seg_str[:idx + len("<|im_end|>")]
            seg_ids = tok(seg_str, add_special_tokens=False)["input_ids"]
            # 在合理位置窗口内精确匹配 seg_ids 序列
            s_ids = tok(s_prompt, add_special_tokens=False)["input_ids"]
            anchor = max(search_from, len(s_ids) - 4)
            found = -1
            for start in range(anchor, min(len(full_ids), anchor + 12)):
                if full_ids[start:start + len(seg_ids)] == seg_ids:
                    found = start
                    break
            if found < 0:
                return None
            for k in range(found, found + len(seg_ids)):
                labels[k] = full_ids[k]
            search_from = found + len(seg_ids)
            ok_any = True
        prefix_msgs.append(m)

    if (not messages or messages[-1].get("role") != "assistant" or not ok_any
            or len(full_ids) > max_len):
        return None
    return {"input_ids": full_ids, "labels": labels}


def load_base_and_lora(r: int, alpha: int, init_adapter: str | None = None, lora_target: str = "attn"):
    import transformers
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training, set_peft_model_state_dict
    from safetensors.torch import load_file
    from transformers import AutoConfig, AutoProcessor, BitsAndBytesConfig

    cfg = AutoConfig.from_pretrained(str(BASE_MODEL), trust_remote_code=True)
    cls_name = {"qwen3_vl": "Qwen3VLForConditionalGeneration", "qwen2_5_vl": "Qwen2_5_VLForConditionalGeneration"}.get(cfg.model_type)
    if not cls_name or not hasattr(transformers, cls_name):
        raise SystemExit(f"不支持的 model_type={cfg.model_type}")
    cls = getattr(transformers, cls_name)
    processor = AutoProcessor.from_pretrained(str(BASE_MODEL), trust_remote_code=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                               bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    model = cls.from_pretrained(str(BASE_MODEL), quantization_config=quant, low_cpu_mem_usage=True,
                                device_map={"": "cuda"}, attn_implementation="sdpa")
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    for n, p in model.named_parameters():
        if "visual" in n or "vision" in n:
            p.requires_grad = False

    target = LORA_MODULES
    if lora_target == "all":
        target = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]

    r_use, alpha_use = r, alpha
    init_dir = None
    if init_adapter:
        init_dir = Path(init_adapter)
        if not init_dir.is_absolute():
            init_dir = ROOT / init_dir
        cfg_p = init_dir / "adapter_config.json"
        if cfg_p.exists():
            acfg = json.loads(cfg_p.read_text(encoding="utf-8"))
            r_use = int(acfg.get("r", r))
            alpha_use = int(acfg.get("lora_alpha", alpha))
            target = acfg.get("target_modules", target)
            if isinstance(target, str):
                target = list(target)

    lora = LoraConfig(r=r_use, lora_alpha=alpha_use, lora_dropout=0.05, bias="none",
                      task_type="CAUSAL_LM", target_modules=list(target))
    model = get_peft_model(model, lora)
    if init_dir is not None:
        sd = load_file(str(init_dir / "adapter_model.safetensors"))
        set_peft_model_state_dict(model, sd)
        del sd
        torch.cuda.empty_cache()
        print(f"已从 {init_dir} 灌入 adapter 权重（r={r_use} alpha={alpha_use}）", flush=True)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    model.train()
    return model, processor


def is_verified_record(r: dict, allow_unverified_agent: bool = False) -> bool:
    """训练准入硬闸：显式失败/未验证样本一律拒绝；AGENT 轨迹默认必须有 passed=True 或 verified=True。"""
    meta = r.get("meta") or {}
    if meta.get("passed") is False or meta.get("verified") is False:
        return False
    if r.get("task_type") == "AGENT" and not allow_unverified_agent:
        if meta.get("passed") is not True and meta.get("verified") is not True:
            return False
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", nargs="+", required=True, help="训练 jsonl 路径（可多个）")
    ap.add_argument("--allow-unverified-agent", action="store_true",
                    help="仅格式 dry-run 用：允许未验证的 AGENT 样本进训练（正式训练严禁开启）")
    ap.add_argument("--mix", default="", help="混入防遗忘的 Stage1 数据 jsonl")
    ap.add_argument("--mix-ratio", type=float, default=0.0, help="mix 样本占总样本比例（0.1 表示抽主样本数*0.1/0.9 条）")
    ap.add_argument("--task-filter", default="", help="逗号分隔的 task_type 白名单，空=全部")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--r", type=int, default=8)
    ap.add_argument("--alpha", type=int, default=16)
    ap.add_argument("--lora-target", default="attn", choices=["attn", "all"])
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--epochs", type=float, default=2.0)
    ap.add_argument("--max-len", type=int, default=1280)
    ap.add_argument("--grad-accum", type=int, default=8)
    ap.add_argument("--max-steps", type=int, default=0, help="最多训练多少个 optimizer step（0=按 epoch）")
    ap.add_argument("--init-adapter", default="")
    ap.add_argument("--ckpt-every", type=int, default=20)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    tf_filter = {x.strip() for x in args.task_filter.split(",") if x.strip()}
    raw_rows = []
    unverified_skip = 0
    for p in args.data:
        with open(p, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    if tf_filter and r.get("task_type") not in tf_filter:
                        continue
                    if not is_verified_record(r, args.allow_unverified_agent):
                        unverified_skip += 1
                        continue
                    raw_rows.append(r)
    main_rows = raw_rows
    if args.mix and args.mix_ratio > 0:
        with open(args.mix, encoding="utf-8") as f:
            mix_pool = [json.loads(line) for line in f if line.strip()]
        mix_pool = [r for r in mix_pool if not r.get("images") and is_verified_record(r, False)
                    and (not tf_filter or r.get("task_type") in tf_filter or r.get("task_type") != "AGENT")]
        n_mix = int(len(main_rows) * args.mix_ratio / (1 - args.mix_ratio))
        random.Random(42).shuffle(mix_pool)
        main_rows = main_rows + mix_pool[:n_mix]
        print(f"混入 Stage1 回放样本 {min(n_mix, len(mix_pool))} 条", flush=True)

    model, processor = load_base_and_lora(args.r, args.alpha, args.init_adapter or None, args.lora_target)
    tok = processor.tokenizer
    trainable = [p for p in model.parameters() if p.requires_grad]

    # 先做编码过滤（训练前全部过滤好，训练循环里不再出现 None 浪费步数）
    samples = []
    overlong = bad = img_skip = 0
    t_enc = time.time()
    for r in main_rows:
        if r.get("images"):
            img_skip += 1
            continue
        msgs = r.get("messages")
        if not isinstance(msgs, list) or not msgs:
            bad += 1
            continue
        enc = encode_multiturn(tok, msgs, args.max_len)
        if enc is None:
            overlong += 1
            continue
        enc["id"] = r.get("id", f"s{len(samples)}")
        enc["task_type"] = r.get("task_type", "")
        samples.append(enc)
    print(f"有效样本 {len(samples)}（超长/边界丢弃 {overlong}，带图跳过 {img_skip}，未验证/失败跳过 {unverified_skip}，无 messages {bad}，预编码 {time.time()-t_enc:.0f}s）", flush=True)
    if not samples:
        raise SystemExit("无有效样本，退出")

    micro_total = max(1, int(len(samples) * args.epochs))
    total_opt_steps = math.ceil(micro_total / args.grad_accum)
    if args.max_steps > 0:
        total_opt_steps = min(total_opt_steps, args.max_steps)

    opt = torch.optim.AdamW(trainable, lr=args.lr)
    state_path = out_dir / "progress.json"
    resume_opt_step = 0
    # 断点续训（只在没指定外部 init_adapter 时自动恢复本 out_dir 的断点）
    if not args.init_adapter and state_path.exists():
        try:
            done0 = int(json.loads(state_path.read_text(encoding="utf-8"))["opt_step"])
            if done0 > 0:
                from safetensors.torch import load_file
                from peft import set_peft_model_state_dict
                sd = load_file(str(out_dir / "adapter_model.safetensors"))
                set_peft_model_state_dict(model, sd)
                del sd
                torch.cuda.empty_cache()
                model.train()
                resume_opt_step = done0
                print(f"[resume] 从 optimizer step {done0} 续训", flush=True)
        except Exception as e:
            print(f"[resume] 恢复失败，从头训练：{e}", flush=True)
            resume_opt_step = 0

    log_path = out_dir / "train_loss.jsonl"
    rng = random.Random(2026)
    losses = []
    opt_step = resume_opt_step
    micro_step = 0
    accum_count = 0
    accum_loss = 0.0
    t0 = time.time()
    stop_flag = False

    def save_ckpt(step: int):
        tmp_dir = out_dir.parent / (out_dir.name + "_tmp")
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir)
        model.save_pretrained(str(tmp_dir))
        processor.save_pretrained(str(tmp_dir))
        out_dir.mkdir(parents=True, exist_ok=True)
        for f in tmp_dir.iterdir():
            os.replace(str(f), str(out_dir / f.name))
        shutil.rmtree(tmp_dir, ignore_errors=True)
        tmp_state = state_path.with_suffix(".tmp")
        tmp_state.write_text(json.dumps({"opt_step": step, "micro_step": micro_step}), encoding="utf-8")
        os.replace(str(tmp_state), str(state_path))

    # 预生成全部 micro-batch 顺序（保证断点续训可精确跳过前 resume_opt_step*grad_accum 个微步）
    micro_schedule: list[int] = []
    for ep in range(max(1, math.ceil(args.epochs))):
        order = list(range(len(samples)))
        rng.shuffle(order)
        micro_schedule.extend(order)

    skip_micro = resume_opt_step * args.grad_accum
    for micro_step in range(skip_micro, len(micro_schedule)):
        if opt_step >= total_opt_steps:
            break
        idx = micro_schedule[micro_step]
        enc = samples[idx]
        ids = torch.tensor([enc["input_ids"]], dtype=torch.long, device="cuda")
        lbl = torch.tensor([enc["labels"]], dtype=torch.long, device="cuda")
        out = model(input_ids=ids, labels=lbl)
        micro_loss_val = float(out.loss.detach().cpu())
        (out.loss / args.grad_accum).backward()
        del out, ids, lbl
        losses.append(micro_loss_val)
        accum_count += 1
        if accum_count >= args.grad_accum:
            torch.nn.utils.clip_grad_norm_(trainable, 1.0)
            opt.step()
            opt.zero_grad(set_to_none=True)
            opt_step += 1
            torch.cuda.empty_cache()
            rec = {"opt_step": opt_step, "micro_step": micro_step + 1, "ep": (micro_step // len(samples)) + 1,
                   "loss_last": round(losses[-1], 4),
                   "avg10": round(sum(losses[-10 * args.grad_accum:]) / max(1, len(losses[-10 * args.grad_accum:])), 4),
                   "gpu_reserved_gb": round(torch.cuda.memory_reserved() / 2**30, 3),
                   "gpu_allocated_gb": round(torch.cuda.memory_allocated() / 2**30, 3),
                   "elapsed_s": round(time.time() - t0, 1)}
            with log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"step {opt_step}/{total_opt_steps} loss={rec['loss_last']:.4f} avg10={rec['avg10']} "
                  f"gpu={rec['gpu_allocated_gb']:.2f}/{rec['gpu_reserved_gb']:.2f}G t={rec['elapsed_s']:.0f}s", flush=True)
            accum_count = 0
            if opt_step % args.ckpt_every == 0 and opt_step < total_opt_steps:
                save_ckpt(opt_step)
    save_ckpt(opt_step)
    if state_path.exists():
        state_path.unlink()
    model.save_pretrained(str(out_dir))
    processor.save_pretrained(str(out_dir))
    report = {"out_dir": str(out_dir), "samples": len(samples), "opt_steps": opt_step,
              "lora_r": args.r, "lora_alpha": args.alpha, "lora_target": args.lora_target,
              "max_len": args.max_len, "lr": args.lr,
              "elapsed_s": round(time.time() - t0, 1),
              "avg_loss": round(sum(losses) / len(losses), 4) if losses else None}
    (out_dir / "train_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
