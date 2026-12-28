"""LCEDA Adapter 训练：文本指令 -> 工具调用 JSON 数组，QLoRA。

与评测共用一个 SYSTEM 提示词（actions/prompt.py），同一份数据格式（data/toolcall_sft.jsonl）。
训练完自动抽 3 条做 greedy 自测，把 parse/schema 结果写进报告 —— 只看 loss 不算数。

用法：
    python train_lceda.py                      # 默认 3 epoch，输出 artifacts/lceda_adapter_v2
    LCEDA_EPOCHS=1 LCEDA_LR=1e-4 python train_lceda.py
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path

# 8G 显存跑 3B QLoRA：开可扩展显存段，减少碎片导致的换页（必须在 import torch 之前设）
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")

import torch

ROOT = Path(__file__).resolve().parent
DATA_FILE = Path(os.getenv("LCEDA_DATA", str(ROOT / "data" / "toolcall_sft.jsonl")))
ADAPTER_DIR = Path(os.getenv("LCEDA_ADAPTER", str(ROOT / "artifacts" / "lceda_adapter_v2")))
REPORT_FILE = Path(os.getenv("LCEDA_REPORT", str(ROOT / "runs" / "lceda_train_v2_report.json")))
MAX_LEN = int(os.getenv("LCEDA_MAX_LEN", "1440"))

OLD_SRC = Path(r"D:\MOD\text\src")
sys.path.insert(0, str(OLD_SRC))
sys.path.insert(0, str(ROOT))
from modeling_v3 import save_adapter  # noqa: E402

from actions.prompt import system_prompt  # noqa: E402
from eval.model_eval import parse_actions, validate_action  # noqa: E402

BASE_MODEL = Path(r"D:\MOD\text\artifacts\base_model_v3")


def load_model_lceda():
    """本项目的加载方式：4bit + LoRA 只挂 attention 四个投影（r=16）。

    共享的 modeling_v3 挂 7 个模块 r=24（55.7M 可训练），在 8G 卡上做 1400+ token
    的 backward 会 OOM；这里收到 4 个模块（约 14M），换来的显存用来放长序列。
    """
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration

    processor = AutoProcessor.from_pretrained(str(BASE_MODEL), trust_remote_code=True)
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        str(BASE_MODEL),
        quantization_config=quant,
        low_cpu_mem_usage=True,
        device_map={"": "cuda"} if torch.cuda.is_available() else None,
        attn_implementation="sdpa",
    )
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    lora = LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    )
    model = get_peft_model(model, lora)
    model.config.use_cache = False
    model.gradient_checkpointing_enable()
    model.enable_input_require_grads()
    return model, processor

# 训评共用同一 SYSTEM（精简版：工具清单 994 tokens，全量 1474 会顶爆 8G 显存）
SYSTEM = system_prompt(compact=True)


def load_samples() -> list[dict]:
    rows = []
    with DATA_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def encode(processor, row: dict, device: str):
    prompt = processor.apply_chat_template(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": row["instruction"]},
        ],
        tokenize=False,
        add_generation_prompt=True,
    )
    answer = json.dumps(row["tools"], ensure_ascii=False)
    full = prompt + answer + (processor.tokenizer.eos_token or "")
    enc = processor.tokenizer(full, return_tensors="pt", padding=False, truncation=True, max_length=MAX_LEN)
    labels = enc["input_ids"].clone()
    prompt_ids = processor.tokenizer(prompt, add_special_tokens=False)["input_ids"]
    labels[:, : min(len(prompt_ids), labels.shape[1])] = -100
    enc["labels"] = labels
    if device == "cuda":
        enc = {k: v.to(device) for k, v in enc.items()}
    return enc


@torch.no_grad()
def probe(model, processor, rows: list[dict], n: int = 3) -> list[dict]:
    """训练后自测：greedy 生成 + 解析 + schema 校验（真实结论，不是估的）。"""
    model.eval()
    out = []
    for row in rows[:n]:
        prompt = processor.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": row["instruction"]}],
            tokenize=False,
            add_generation_prompt=True,
        )
        enc = processor.tokenizer(prompt, return_tensors="pt").to("cuda")
        gen = model.generate(**enc, max_new_tokens=384, do_sample=False)
        text = processor.tokenizer.decode(gen[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
        acts, err = parse_actions(text)
        issues: list[str] = []
        if acts is not None:
            for a in acts:
                issues.extend(validate_action(a))
        out.append({
            "id": row["id"],
            "instruction": row["instruction"],
            "raw": text[:600],
            "parse_ok": acts is not None,
            "parse_kind": err or "ok",
            "schema_issues": issues[:5],
            "expect_actions": [t["action"] for t in row["tools"]],
            "emitted_actions": [a.get("action") for a in (acts or []) if isinstance(a, dict)],
        })
    model.train()
    return out


def main() -> None:
    epochs = int(os.getenv("LCEDA_EPOCHS", "3"))
    lr = float(os.getenv("LCEDA_LR", "1e-4"))
    max_steps = int(os.getenv("LCEDA_MAX_STEPS", "0"))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rows = load_samples()
    if not rows:
        raise SystemExit(f"no samples in {DATA_FILE}")

    model, processor = load_model_lceda()
    if torch.cuda.is_available():
        # 8G 物理显存：把本进程上限压到 92%，避免 reserved 超过物理显存后
        # Windows 把显存溢出到系统内存（一换页，单步从 8s 变 48s）
        torch.cuda.set_per_process_memory_fraction(0.95)
    trainable = [p for p in model.parameters() if p.requires_grad]
    n_train = sum(p.numel() for p in trainable)
    opt = torch.optim.AdamW(trainable, lr=lr)
    model.train()

    total_steps = epochs * len(rows)
    if max_steps:
        total_steps = min(total_steps, max_steps)
    print(f"samples={len(rows)} epochs={epochs} steps={total_steps} trainable={n_train:,} lr={lr}",
          flush=True)
    start = time.time()
    losses: list[float] = []
    step = 0
    for ep in range(epochs):
        order = rows[:]
        random.Random(1000 + ep).shuffle(order)
        for row in order:
            enc = encode(processor, row, device)
            out = model(**enc)
            loss = out.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            opt.zero_grad(set_to_none=True)
            losses.append(float(loss.detach().cpu()))
            step += 1
            del out, loss, enc
            if step % 5 == 0:
                torch.cuda.empty_cache()
            if step % 10 == 0 or step == total_steps:
                print(f"  step {step}/{total_steps} ep={ep + 1} loss={losses[-1]:.4f} "
                      f"avg10={sum(losses[-10:]) / len(losses[-10:]):.4f} "
                      f"elapsed={time.time() - start:.0f}s "
                      f"gpu={torch.cuda.memory_allocated() / 2**30:.2f}/{torch.cuda.memory_reserved() / 2**30:.2f}G",
                      flush=True)
            if max_steps and step >= max_steps:
                break
        if max_steps and step >= max_steps:
            break

    ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
    save_adapter(model, processor, ADAPTER_DIR)
    torch.cuda.empty_cache()
    probes = probe(model, processor, rows, n=3)

    report = {
        "data": str(DATA_FILE),
        "samples": len(rows),
        "steps": step,
        "epochs": epochs,
        "learning_rate": lr,
        "max_len": MAX_LEN,
        "avg_loss": sum(losses) / len(losses),
        "first10_avg": sum(losses[:10]) / 10,
        "last10_avg": sum(losses[-10:]) / 10,
        "elapsed_s": round(time.time() - start, 2),
        "adapter_dir": str(ADAPTER_DIR),
        "base_model": str(BASE_MODEL),
        "probe": probes,
    }
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "probe"}, ensure_ascii=False, indent=2))
    for p in probes:
        print(f"  probe {p['id']} parse={p['parse_ok']} issues={p['schema_issues']} "
              f"emitted={p['emitted_actions']} expect={p['expect_actions']}", flush=True)


if __name__ == "__main__":
    main()
