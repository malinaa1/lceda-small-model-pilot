"""LCEDA Adapter 训练：文本指令 -> 高层动作序列，QLoRA。"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "lceda_samples.jsonl"
ADAPTER_DIR = ROOT / "artifacts" / "lceda_adapter"
REPORT_FILE = ROOT / "runs" / "lceda_train_report.json"

OLD_SRC = Path(r"D:\MOD\text\src")
sys.path.insert(0, str(OLD_SRC))
from modeling_v3 import load_model_and_processor, save_adapter  # noqa: E402

BASE_MODEL = Path(r"D:\MOD\text\artifacts\base_model_v3")

from actions.prompt import system_prompt  # noqa: E402

# 训评共用同一 SYSTEM（含 39 工具清单 + 工作纪律），避免分布漂移
SYSTEM = system_prompt()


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
    enc = processor.tokenizer(full, return_tensors="pt", padding=False, truncation=True, max_length=2048)
    labels = enc["input_ids"].clone()
    prompt_ids = processor.tokenizer(prompt, add_special_tokens=False)["input_ids"]
    labels[:, : len(prompt_ids)] = -100
    enc["labels"] = labels
    if device == "cuda":
        enc = {k: v.to(device) for k, v in enc.items()}
    return enc


def main() -> None:
    steps = int(os.getenv("LCEDA_STEPS", "12"))
    lr = float(os.getenv("LCEDA_LR", "5e-5"))
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rows = load_samples()
    if not rows:
        raise SystemExit("no samples; run data/build_samples.py first")

    model, processor = load_model_and_processor(BASE_MODEL)
    trainable = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(trainable, lr=lr)
    model.train()
    start = time.time()
    losses = []
    for step in range(steps):
        row = rows[step % len(rows)]
        enc = encode(processor, row, device)
        out = model(**enc)
        loss = out.loss
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        opt.step()
        opt.zero_grad(set_to_none=True)
        losses.append(float(loss.detach().cpu()))

    ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
    save_adapter(model, processor, ADAPTER_DIR)
    report = {
        "samples": len(rows),
        "steps": steps,
        "learning_rate": lr,
        "avg_loss": sum(losses) / len(losses),
        "losses": losses,
        "elapsed_s": round(time.time() - start, 2),
        "adapter_dir": str(ADAPTER_DIR),
        "base_model": str(BASE_MODEL),
    }
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
