"""4B 训练显存实测：把 PLAN_V3 §1.3 的三组配置逐个真跑 forward+backward，量峰值。

不靠估算。每组用真实模型 + 真实 LoRA + 真实 max_len 长度的假 batch，
跑一次前向+反向，读 torch 的 max_memory_allocated / reserved。

用法：
    python scratch/probe_vram_4b.py                # 跑全部三组
    python scratch/probe_vram_4b.py --only A       # 只跑 A 组
结果：runs/vram_4b.json（可反复追加，带时间戳）
"""

from __future__ import annotations

import argparse
import gc
import json
import os
import sys
import time
import traceback
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import BitsAndBytesConfig, Qwen3VLForConditionalGeneration

ROOT = Path(__file__).resolve().parents[1]
MODEL = r"D:\MOD\text\artifacts\base_model_v4"
OUT = ROOT / "runs" / "vram_4b.json"

# PLAN_V3 §1.3 三组配置
CONFIGS = {
    "A": {"max_len": 1440, "r": 16, "label": "激进：1440/r16，原本判不可行，BUG 修正后重验"},
    "B": {"max_len": 1280, "r": 16, "label": "首选：1280/r16"},
    "C": {"max_len": 1024, "r": 8, "label": "兜底：1024/r8"},
}


def vram() -> dict:
    free, total = torch.cuda.mem_get_info()
    return {
        "total_mb": round(total / 1048576, 0),
        "free_mb": round(free / 1048576, 0),
        "used_mb": round((total - free) / 1048576, 0),
    }


def run_one(key: str, cfg: dict) -> dict:
    max_len, r = cfg["max_len"], cfg["r"]
    print(f"\n{'='*66}\n[{key}] {cfg['label']}  max_len={max_len} r={r}", flush=True)
    before = vram()
    print(f"  加载前显存: {before}", flush=True)

    t0 = time.time()
    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = Qwen3VLForConditionalGeneration.from_pretrained(
        MODEL,
        quantization_config=bnb,
        device_map={"": 0},
        attn_implementation="sdpa",
        low_cpu_mem_usage=True,
    )
    load_s = time.time() - t0
    after_load = vram()
    print(f"  加载完成 {load_s:.0f}s  模型占用: {after_load['used_mb'] - before['used_mb']:.0f} MB", flush=True)

    # 冻结视觉塔：ViT 参数量大且与工具调用无关，冻结是既定方案
    visual_params = 0
    for name, p in model.named_parameters():
        if "visual" in name:
            p.requires_grad = False
            visual_params += p.numel()
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    lora = LoraConfig(
        r=r,
        lora_alpha=r * 2,
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = get_peft_model(model, lora)
    trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    print(f"  冻结 ViT 参数 {visual_params/1e6:.1f}M；LoRA 可训练 {trainable/1e6:.2f}M", flush=True)

    torch.cuda.reset_peak_memory_stats()
    model.train()
    input_ids = torch.randint(100, 3000, (1, max_len), device="cuda")
    attn = torch.ones_like(input_ids)
    t1 = time.time()
    out = model(input_ids=input_ids, attention_mask=attn, labels=input_ids)
    fwd_s = time.time() - t1
    t2 = time.time()
    out.loss.backward()
    bwd_s = time.time() - t2

    rec = {
        "key": key,
        "label": cfg["label"],
        "max_len": max_len,
        "r": r,
        "loss": round(float(out.loss), 4),
        "load_s": round(load_s, 1),
        "fwd_s": round(fwd_s, 1),
        "bwd_s": round(bwd_s, 1),
        "trainable_m": round(trainable / 1e6, 2),
        "frozen_vit_m": round(visual_params / 1e6, 1),
        "peak_allocated_mb": round(torch.cuda.max_memory_allocated() / 1048576, 0),
        "peak_reserved_mb": round(torch.cuda.max_memory_reserved() / 1048576, 0),
        "before": before,
        "after_load_used_mb": after_load["used_mb"],
        "ok": True,
    }
    print(f"  loss={rec['loss']}  fwd {fwd_s:.1f}s  bwd {bwd_s:.1f}s", flush=True)
    print(f"  >>> 峰值 allocated {rec['peak_allocated_mb']:.0f} MB / reserved {rec['peak_reserved_mb']:.0f} MB", flush=True)

    del out, input_ids, attn, model
    gc.collect()
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    print(f"  释放后显存: {vram()}", flush=True)
    return rec


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default=None, choices=list(CONFIGS))
    args = ap.parse_args()

    print(f"GPU: {torch.cuda.get_device_name(0)}", flush=True)
    print(f"起始显存: {vram()}", flush=True)

    keys = [args.only] if args.only else list(CONFIGS)
    results = []
    for k in keys:
        try:
            results.append(run_one(k, CONFIGS[k]))
        except Exception as exc:  # noqa: BLE001
            print(f"[{k}] 失败: {type(exc).__name__}: {exc}", flush=True)
            traceback.print_exc()
            results.append({"key": k, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
            gc.collect()
            torch.cuda.empty_cache()

    old = []
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            old = []
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(
        json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "runs": old + results},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"\n{'='*66}\n汇总", flush=True)
    for r in results:
        if r.get("ok"):
            print(f"  {r['key']}  {r['max_len']}/r{r['r']}  峰值 {r['peak_allocated_mb']:.0f} MB "
                  f"(reserved {r['peak_reserved_mb']:.0f})  可训练 {r['trainable_m']}M", flush=True)
        else:
            print(f"  {r['key']}  失败: {r.get('error')}", flush=True)
    print(f"\n已写入 {OUT}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
