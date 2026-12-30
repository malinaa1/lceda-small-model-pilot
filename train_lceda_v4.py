"""4B 模板选择范式训练（QLoRA）。

与 train_lceda.py 的区别（不能直接改老的，3B 那条线还要留着做对照）：
  1. 底座换成 Qwen3-VL-4B，模型类**按 config.json 的 model_type 选**，不靠猜。
     用 Qwen3VL 的类去接 Qwen2.5-VL 的权重会崩在 rope_scaling（holdout 阶段踩过）。
  2. max_len 1280 / r=16 —— 这是 scratch/probe_vram_4b.py 实测出来的 B 组：
     allocated 7015MB / **reserved 7728MB**，关掉 EDA 后余量约 460MB。
     A 组 1440/r16 reserved 8326MB 已超物理 8188，必 OOM，不试。
  3. 不设 expandable_segments —— Windows 不支持；也不设 memory_fraction
     （0.92 那档实测会把 allocator 夹死直接 OOM）。
  4. 数据是 data/template_sft_v4.jsonl：answer 是 {"template"|"ask"|"refuse"} 单对象，
     不是 43 工具的数组。SYSTEM 用 actions/prompt_v4.py（模板清单动态生成）。
  5. 保存走 peft 标准 save_pretrained，不依赖 D:\MOD\text\src\modeling_v3。

用法：
    python train_lceda_v4.py                       # 默认 3 epoch
    LCEDA_EPOCHS=1 python train_lceda_v4.py        # 冒烟
    LCEDA_MAX_STEPS=40 python train_lceda_v4.py    # 限步
"""

from __future__ import annotations

import json
import os
import random
import sys
import time
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent
DATA_FILE = Path(os.getenv("LCEDA_DATA", str(ROOT / "data" / "template_sft_v4.jsonl")))
ADAPTER_DIR = Path(os.getenv("LCEDA_ADAPTER", str(ROOT / "artifacts" / "lceda_adapter_v4")))
REPORT_FILE = Path(os.getenv("LCEDA_REPORT", str(ROOT / "runs" / "lceda_train_v4_report.json")))
MAX_LEN = int(os.getenv("LCEDA_MAX_LEN", "1280"))
BASE_MODEL = Path(os.getenv("LCEDA_BASE", r"D:\MOD\text\artifacts\base_model_v4"))

sys.path.insert(0, str(ROOT))
from actions.prompt_v4 import system_prompt_v4  # noqa: E402

SYSTEM = system_prompt_v4()
LIB_IDS = {p.stem for p in (ROOT / "template" / "library").glob("*.json")}


def load_model():
    import transformers
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    from transformers import AutoConfig, AutoProcessor, BitsAndBytesConfig

    cfg = AutoConfig.from_pretrained(str(BASE_MODEL), trust_remote_code=True)
    cls_name = {
        "qwen3_vl": "Qwen3VLForConditionalGeneration",
        "qwen2_5_vl": "Qwen2_5_VLForConditionalGeneration",
    }.get(cfg.model_type)
    if cls_name is None or not hasattr(transformers, cls_name):
        raise SystemExit(f"没有对应的模型类：model_type={cfg.model_type}")
    cls = getattr(transformers, cls_name)
    print(f"底座 {BASE_MODEL.name} model_type={cfg.model_type} → {cls_name}", flush=True)

    processor = AutoProcessor.from_pretrained(str(BASE_MODEL), trust_remote_code=True)
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = cls.from_pretrained(
        str(BASE_MODEL),
        quantization_config=quant,
        low_cpu_mem_usage=True,
        device_map={"": "cuda"},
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


def load_samples() -> list[dict]:
    rows = []
    with DATA_FILE.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def encode(processor, row: dict):
    prompt = processor.apply_chat_template(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": row["instruction"]},
        ],
        tokenize=False,
        add_generation_prompt=True,
    )
    # answer 是紧凑单行 JSON —— 训练时要模型也输出紧凑单行，别带缩进
    answer = json.dumps(row["target"], ensure_ascii=False, separators=(",", ":"))
    full = prompt + answer + (processor.tokenizer.eos_token or "")
    enc = processor.tokenizer(full, return_tensors="pt", padding=False,
                              truncation=True, max_length=MAX_LEN)
    labels = enc["input_ids"].clone()
    prompt_ids = processor.tokenizer(prompt, add_special_tokens=False)["input_ids"]
    labels[:, : min(len(prompt_ids), labels.shape[1])] = -100
    enc["labels"] = labels
    return {k: v.to("cuda") for k, v in enc.items()}, len(prompt_ids), enc["input_ids"].shape[1]


def judge(text: str, target: dict) -> dict:
    """自测判定：输出是三类之一吗？template 是否选对、params 是否对。"""
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        t = t.split("\n", 1)[1] if "\n" in t else t
    obj = None
    try:
        obj = json.loads(t)
    except Exception:
        i, j = t.find("{"), t.rfind("}")
        if i >= 0 and j > i:
            try:
                obj = json.loads(t[i:j + 1])
            except Exception:
                obj = None
    if not isinstance(obj, dict):
        return {"parse": False, "kind": None, "right": False, "raw_kind": "非JSON"}

    kind = "template" if "template" in obj else ("ask" if "ask" in obj else ("refuse" if "refuse" in obj else None))
    want = "template" if "template" in target else ("ask" if "ask" in target else "refuse")
    right = kind == want
    if right and kind == "template":
        right = obj.get("template") == target.get("template")
        if right:
            got = obj.get("params") or {}
            exp = target.get("params") or {}
            # 只查期望槽位，模型多填的槽位不算错（但记下来）
            right = all(got.get(k) == v for k, v in exp.items())
    return {"parse": True, "kind": kind, "right": right, "raw_kind": kind,
            "got": obj, "want": target}


@torch.no_grad()
def probe(model, processor, rows: list[dict], n: int = 6) -> list[dict]:
    model.eval()
    out = []
    # 抽前 n 条 + 一条 refuse + 一条 ask，保证三类都被看见
    pick = rows[:3] + [r for r in rows if "refuse" in r["target"]][:2] \
        + [r for r in rows if "ask" in r["target"]][:1]
    for row in pick[:n]:
        prompt = processor.apply_chat_template(
            [{"role": "system", "content": SYSTEM}, {"role": "user", "content": row["instruction"]}],
            tokenize=False, add_generation_prompt=True,
        )
        enc = processor.tokenizer(prompt, return_tensors="pt").to("cuda")
        gen = model.generate(**enc, max_new_tokens=256, do_sample=False)
        text = processor.tokenizer.decode(gen[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)
        out.append({"id": row["id"], "instruction": row["instruction"],
                    "raw": text[:400], **judge(text, row["target"])})
    model.train()
    return out


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    epochs = int(os.getenv("LCEDA_EPOCHS", "3"))
    lr = float(os.getenv("LCEDA_LR", "1e-4"))
    max_steps = int(os.getenv("LCEDA_MAX_STEPS", "0"))
    rows = load_samples()
    if not rows:
        raise SystemExit(f"no samples in {DATA_FILE}")
    print(f"数据 {DATA_FILE.name} 共 {len(rows)} 条；SYSTEM {len(SYSTEM)} 字", flush=True)

    model, processor = load_model()
    trainable = [p for p in model.parameters() if p.requires_grad]
    n_train = sum(p.numel() for p in trainable)
    # ViT 冻掉：视觉塔不参与本任务，白占显存
    # 冻 ViT：视觉塔不参与本任务。注意 Qwen3-VL 的视觉参数名不一定含 "visual"，
    # 首次只判 "visual" 计数为 0 而误以为没冻上；实际它们本就不在 LoRA 列表里。
    frozen_vit = 0
    for name, p in model.named_parameters():
        if ("visual" in name or "vision" in name) and p.requires_grad:
            p.requires_grad = False
            frozen_vit += p.numel()
    trainable = [p for p in model.parameters() if p.requires_grad]

    opt = torch.optim.AdamW(trainable, lr=lr)
    model.train()

    total_steps = epochs * len(rows)
    if max_steps:
        total_steps = min(total_steps, max_steps)
    print(f"samples={len(rows)} epochs={epochs} steps={total_steps} "
          f"trainable={n_train:,} (冻 ViT {frozen_vit:,}) lr={lr} max_len={MAX_LEN}", flush=True)

    start = time.time()
    losses: list[float] = []
    step = 0

    # ---- 断点续训：GPU 偶发卡死（util 100% 但 step 不动）时，杀掉重跑并置 LCEDA_RESUME=1 即可接着跑 ----
    ckpt_every = int(os.getenv("LCEDA_CKPT_EVERY", "10"))
    state_path = ADAPTER_DIR / "progress.json"
    resume_step = 0
    if os.getenv("LCEDA_RESUME", "0") == "1" and state_path.exists():
        try:
            done0 = int(json.loads(state_path.read_text(encoding="utf-8"))["step"])
            if done0 > 0:
                # 注意：不要用 model.load_adapter()/set_adapter()——实测会让 Qwen3VL+4bit 下一次 forward
                # 退化成非 checkpoint 全量激活（alloc 爆到 13.9G 直接 OOM）。直接灌 safetensors 权重稳妥。
                from safetensors.torch import load_file
                from peft import set_peft_model_state_dict
                sd = load_file(str(ADAPTER_DIR / "adapter_model.safetensors"))
                res = set_peft_model_state_dict(model, sd)
                del sd
                torch.cuda.empty_cache()
                model.train()
                resume_step = done0
                print(f"[resume] 从 step {resume_step} 续训（{ADAPTER_DIR.name}）", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[resume] 续训失败，从头开始：{e}", flush=True)
            resume_step = 0

    for ep in range(epochs):
        order = rows[:]
        random.Random(2000 + ep).shuffle(order)
        for row in order:
            if step < resume_step:  # 已训过的步直接跳过（shuffle 种子固定，顺序可复现）
                step += 1
                continue
            enc, n_prompt, n_all = encode(processor, row)
            if n_all >= MAX_LEN:
                print(f"  ⚠️ {row['id']} 被截断到 {MAX_LEN}（原本 {n_all}）", flush=True)
            out = model(**enc)
            loss = out.loss
            loss.backward()
            torch.nn.utils.clip_grad_norm_(trainable, 1.0)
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
                      f"gpu={torch.cuda.memory_allocated() / 2**30:.2f}/"
                      f"{torch.cuda.memory_reserved() / 2**30:.2f}G", flush=True)
                (ROOT / "runs" / "train_v4_loss.jsonl").open("a", encoding="utf-8").write(
                    json.dumps({"step": step, "loss": losses[-1],
                                "avg10": sum(losses[-10:]) / len(losses[-10:]),
                                "reserved_gb": torch.cuda.memory_reserved() / 2**30}) + "\n")
            if step % ckpt_every == 0 and step < total_steps:
                # 原子落盘：先写 _tmp 目录，再逐个 os.replace 进 ADAPTER_DIR，最后原子写 progress.json。
                # 这样看门狗在保存中途杀进程也不会写出半个 safetensors 把断点弄坏（踩过：续训 load_file 报错后从头重训）。
                import shutil
                ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
                tmp_dir = ADAPTER_DIR.parent / (ADAPTER_DIR.name + "_tmp")
                if tmp_dir.exists():
                    shutil.rmtree(tmp_dir)
                model.save_pretrained(str(tmp_dir))
                for f in tmp_dir.iterdir():
                    os.replace(str(f), str(ADAPTER_DIR / f.name))
                shutil.rmtree(tmp_dir, ignore_errors=True)
                tmp_state = state_path.with_suffix(".tmp")
                tmp_state.write_text(json.dumps({"step": step, "ep": ep}), encoding="utf-8")
                os.replace(str(tmp_state), str(state_path))
            if max_steps and step >= max_steps:
                break
        if max_steps and step >= max_steps:
            break

    ADAPTER_DIR.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(ADAPTER_DIR))
    processor.save_pretrained(str(ADAPTER_DIR))
    if state_path.exists():
        state_path.unlink()  # 训练正常收尾：清掉断点标记
    torch.cuda.empty_cache()

    probes = probe(model, processor, rows, n=6)

    report = {
        "data": str(DATA_FILE), "samples": len(rows), "steps": step, "epochs": epochs,
        "learning_rate": lr, "max_len": MAX_LEN, "lora_r": 16,
        "avg_loss": sum(losses) / len(losses),
        "first10_avg": sum(losses[:10]) / 10,
        "last10_avg": sum(losses[-10:]) / 10,
        "elapsed_s": round(time.time() - start, 2),
        "adapter_dir": str(ADAPTER_DIR), "base_model": str(BASE_MODEL),
        "probe_right": sum(1 for p in probes if p.get("right")),
        "probe_total": len(probes),
        "probe": probes,
    }
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    REPORT_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "probe"}, ensure_ascii=False, indent=2))
    for p in probes:
        print(f"  probe {p['id']} parse={p['parse']} kind={p['kind']} right={p['right']}", flush=True)
        print(f"        got={json.dumps(p.get('got'), ensure_ascii=False)[:180]}", flush=True)
        print(f"        want={json.dumps(p.get('want'), ensure_ascii=False)[:180]}", flush=True)


if __name__ == "__main__":
    main()
