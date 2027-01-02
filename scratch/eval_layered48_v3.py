"""48 题分层评测（base / mix_v2 / mix_v3 三方纯 GPU 对照，exact_json 精确评分）。
严格沿用 eval_layered48.py 已验证的 Qwen3VLForConditionalGeneration + tokenizer + disable_adapter 调用方式。
"""
from __future__ import annotations
import json, time, sys
from pathlib import Path
import torch
import transformers
from transformers import AutoConfig, AutoProcessor, BitsAndBytesConfig
from peft import PeftModel

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
BASE = r"D:\MOD\text\artifacts\base_model_v4"
V2 = str(ROOT / "artifacts/lceda_4b_mix_v2")
V3 = str(ROOT / "artifacts/lceda_4b_mix_v3")
V4 = str(ROOT / "artifacts/lceda_4b_mix_v4")
V5 = str(ROOT / "artifacts/lceda_4b_mix_v5")
TAG_ADAPTERS = {"mix_v2": V2, "mix_v3": V3, "mix_v4": V4, "mix_v5": V5}
OUT_REPORT = ROOT / "reports/eval_layered48_mix_v3.json"
PROG = ROOT / "reports/eval_layered48_v3_progress.json"
SYS = "[TASK:KNOW] 你是嘉立创EDA专业版PCB数据助手。只依据给定上下文作答，不编造。"


def extract_json(text: str):
    t = (text or "").strip()
    if t.startswith("FINAL:"):
        t = t[len("FINAL:"):].strip()
    if "```" in t:
        parts = t.split("```")
        for p in parts[1::2]:
            s = p.strip()
            if s.startswith("json"):
                s = s[4:].strip()
            if s.startswith("{") or s.startswith("["):
                t = s
                break
    a = t.find("{")
    b = t.rfind("}")
    if a >= 0 and b > a:
        try:
            return json.loads(t[a:b + 1]), True
        except Exception:
            pass
    try:
        return json.loads(t), True
    except Exception:
        return None, False


def val_eq(g, a) -> bool:
    if isinstance(g, bool) or isinstance(a, bool):
        return isinstance(g, bool) and isinstance(a, bool) and g == a
    if isinstance(g, (int, float)) and isinstance(a, (int, float)):
        return abs(float(g) - float(a)) <= 1e-3
    if isinstance(g, dict) and isinstance(a, dict):
        return set(g.keys()) == set(a.keys()) and all(val_eq(g[k], a[k]) for k in g)
    if isinstance(g, list) and isinstance(a, list):
        return len(g) == len(a) and all(val_eq(x, y) for x, y in zip(g, a))
    return g == a


def run_group(name, items, gen_fn):
    details = []
    n_pass = n_parse = 0
    for i, it in enumerate(items):
        msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": it["question"]}]
        raw = gen_fn(msgs)
        got, ok = extract_json(raw)
        passed = bool(ok and isinstance(got, dict) and val_eq(got, it["answer"]))
        n_parse += int(ok)
        n_pass += int(passed)
        details.append({
            "id": it["id"], "group": it["group"], "cleanHoldout": bool(it.get("cleanHoldout")),
            "jsonParseOk": bool(ok), "exactPass": passed,
            "got": got, "gt": it["answer"], "raw": raw[:500],
        })
        PROG.write_text(json.dumps({
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "model": name,
            "done": i + 1, "total": len(items), "passSoFar": n_pass, "parseOkSoFar": n_parse,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
    return details


def summarize(details):
    def rate(rows):
        n = len(rows)
        return {"n": n, "exactPass": sum(1 for r in rows if r["exactPass"]),
                "exactRate": round(sum(1 for r in rows if r["exactPass"]) / n, 4) if n else None,
                "jsonParseRate": round(sum(1 for r in rows if r["jsonParseOk"]) / n, 4) if n else None}
    return {
        "all": rate(details),
        "cleanHoldout": rate([r for r in details if r.get("cleanHoldout")]),
        "rule13": rate([r for r in details if not r.get("cleanHoldout")]),
        "L2": rate([r for r in details if r["group"] == "L2"]),
        "L4": rate([r for r in details if r["group"] == "L4"]),
        "L6+": rate([r for r in details if r["group"] == "L6+"]),
    }


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="base,mix_v2,mix_v3", help="逗号分隔，如 base,mix_v2,mix_v3 或 mix_v4")
    ap.add_argument("--out", default=str(OUT_REPORT))
    args = ap.parse_args()
    tags = [t.strip() for t in args.models.split(",") if t.strip()]
    out_path = Path(args.out)
    valid_tags = {"base", "mix_v2", "mix_v3", "mix_v4", "mix_v5"}
    bad = [t for t in tags if t not in valid_tags]
    if bad:
        raise SystemExit(f"unknown tags {bad} (expect {sorted(valid_tags)})")
    t0 = time.time()
    sys.stdout.reconfigure(encoding="utf-8")
    items = json.loads((ROOT / "eval/holdout_layered_48.json").read_text(encoding="utf-8"))["items"]
    cls = getattr(transformers, "Qwen3VLForConditionalGeneration")
    proc = AutoProcessor.from_pretrained(BASE, trust_remote_code=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    model = cls.from_pretrained(BASE, quantization_config=quant, low_cpu_mem_usage=True, device_map={"": "cuda"}, attn_implementation="sdpa")
    model.config.use_cache = True
    model = PeftModel.from_pretrained(model, V2, adapter_name="mix_v2")
    model.load_adapter(V3, adapter_name="mix_v3")
    extra = [t for t in tags if t not in ("base", "mix_v2", "mix_v3")]
    for tag in extra:
        adp = TAG_ADAPTERS.get(tag)
        if not adp or not Path(adp, "adapter_model.safetensors").exists():
            raise SystemExit(f"adapter missing for {tag}: {adp}")
        model.load_adapter(adp, adapter_name=tag)
    model.eval()

    @torch.no_grad()
    def gen(msgs):
        prompt_str = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = proc.tokenizer(prompt_str, return_tensors="pt", add_special_tokens=False).to("cuda")
        out_ids = model.generate(**enc, max_new_tokens=220, do_sample=False, use_cache=True,
                                 pad_token_id=proc.tokenizer.eos_token_id)
        return proc.tokenizer.decode(out_ids[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    out = {"startedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "note": "48题 exact_json；35 cleanHoldout + 13 规则题分开统计", "results": {}}
    for tag in tags:
        if tag == "base":
            with model.disable_adapter():
                det = run_group("base", items, gen)
        else:
            # peft 0.18：load_adapter 不会自动激活新 adapter，必须显式 set_adapter
            model.set_adapter(tag)
            model.eval()
            det = run_group(tag, items, gen)
        out["results"][tag] = {"summary": summarize(det), "details": det}
        out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[done] {tag}:", json.dumps(out["results"][tag]["summary"], ensure_ascii=False), flush=True)

    out["finishedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    out["wallMinutes"] = round((time.time() - t0) / 60, 2)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    PROG.write_text(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "models": tags, "doneAll": True,
                                "wallMinutes": out["wallMinutes"], "out": str(out_path)}, ensure_ascii=False), encoding="utf-8")
    print("ALL_DONE", out["wallMinutes"], flush=True)


if __name__ == "__main__":
    main()
