# -*- coding: utf-8 -*-
"""P0-1 第一段：4B（base / mix_v2 / mix_v3）做 harness_pack_v3 的 W01–W40「需求→网表」评测。
纯 GPU 推理，不碰 EDA 桌面。答案落 eval/harness_pack_v3/runs/{tag}/{id}.json，可断点续跑。
"""
from __future__ import annotations
import contextlib, json, sys, time
from pathlib import Path
import torch
import transformers
from transformers import AutoProcessor, BitsAndBytesConfig
from peft import PeftModel

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
BASE = r"D:\MOD\text\artifacts\base_model_v4"
V2 = str(ROOT / "artifacts/lceda_4b_mix_v2")
V3 = str(ROOT / "artifacts/lceda_4b_mix_v3")
V4 = str(ROOT / "artifacts/lceda_4b_mix_v4")
V5 = str(ROOT / "artifacts/lceda_4b_mix_v5")
TASKS_DIR = ROOT / "eval/harness_pack_v3/tasks_v3"
TASKS_JSON = ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json"
RUNS_DIR = ROOT / "eval/harness_pack_v3/runs"
OUT_REPORT = ROOT / "reports/eval_harness_v3_4b.json"
PROG = ROOT / "reports/eval_harness_v3_4b_progress.json"
SYS = "你是嘉立创EDA专业版电路设计助手。只依据题面给的需求与器件清单作答，按题面要求只输出一个 JSON 对象，不要输出其它文字。"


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
            if s.startswith("{"):
                t = s
                break
    a = t.find("{")
    b = t.rfind("}")
    if a >= 0 and b > a:
        try:
            return json.loads(t[a:b + 1])
        except Exception:
            pass
    try:
        return json.loads(t)
    except Exception:
        pass
    # 容错：模型输出「合法 JSON 对象 + 尾随杂讯」时，解析第一个完整对象（旧版会整段判失败）
    if a >= 0:
        try:
            obj, _ = json.JSONDecoder().raw_decode(t[a:])
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
    return None


def max_new_for_level(level: str) -> int:
    """T4/T5 题面器件多（30~48 个），给 1200；其余 800。

    历史 bug（2027-01-02 修复）：旧代码用 `any(x in tid for x in ("T4","T5"))` 判断，
    但题号是 W01..W40，永远不命中 → 全部 40 题都只给 800 tokens，T4/T5 答案被截断，
    L0 解析率与 L2 rubric 被系统性压低（mix_v4 29 个解析失败里 28 个正好截在 800）。
    """
    return 1200 if str(level or "").upper() in ("T4", "T5") else 800


def main():
    t0 = time.time()
    sys.stdout.reconfigure(encoding="utf-8")
    models = ["base", "mix_v2", "mix_v3"]
    if "--models" in sys.argv:
        models = sys.argv[sys.argv.index("--models") + 1].split(",")
    runs_dir = RUNS_DIR
    if "--runs-dir" in sys.argv:
        runs_dir = Path(sys.argv[sys.argv.index("--runs-dir") + 1])
    out_report = OUT_REPORT
    if "--out" in sys.argv:
        out_report = Path(sys.argv[sys.argv.index("--out") + 1])

    tasks_meta = json.loads(TASKS_JSON.read_text(encoding="utf-8"))["tasks"]
    ids = [t["id"] for t in tasks_meta]
    level_by_id = {t["id"]: t.get("level") for t in tasks_meta}

    cls = getattr(transformers, "Qwen3VLForConditionalGeneration")
    proc = AutoProcessor.from_pretrained(BASE, trust_remote_code=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    model = cls.from_pretrained(BASE, quantization_config=quant, low_cpu_mem_usage=True, device_map={"": "cuda"}, attn_implementation="sdpa")
    model.config.use_cache = True
    model = PeftModel.from_pretrained(model, V2, adapter_name="mix_v2")
    model.load_adapter(V3, adapter_name="mix_v3")
    if "mix_v4" in models:
        if not Path(V4, "adapter_model.safetensors").exists():
            raise SystemExit(f"mix_v4 adapter missing: {V4}")
        model.load_adapter(V4, adapter_name="mix_v4")
    if "mix_v5" in models:
        if not Path(V5, "adapter_model.safetensors").exists():
            raise SystemExit(f"mix_v5 adapter missing: {V5}")
        model.load_adapter(V5, adapter_name="mix_v5")
    model.eval()

    @torch.no_grad()
    def gen(msgs, max_new=900):
        prompt_str = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = proc.tokenizer(prompt_str, return_tensors="pt", add_special_tokens=False).to("cuda")
        out_ids = model.generate(**enc, max_new_tokens=max_new, do_sample=False, use_cache=True,
                                 pad_token_id=proc.tokenizer.eos_token_id)
        gen_ids = out_ids[0][enc["input_ids"].shape[1]:]
        hit_cap = int(gen_ids.shape[0]) >= int(max_new)
        return proc.tokenizer.decode(gen_ids, skip_special_tokens=True).strip(), hit_cap

    all_out = {}
    if out_report.exists():
        try:
            all_out = json.loads(out_report.read_text(encoding="utf-8"))
        except Exception:
            all_out = {}
    if "results" not in all_out:
        all_out = {"results": {}}

    for tag in models:
        # peft 0.18：load_adapter 不会自动激活新 adapter；from_pretrained 后 active 一直是 mix_v2。
        # 旧版脚本漏了切换 → base/mix_v3 跑出来的其实都是 mix_v2 的答案（已隔离到 runs_bug_active_adapter）。
        if tag == "base":
            ctx = model.disable_adapter()
            active_label = "none(base)"
        elif tag in ("mix_v2", "mix_v3", "mix_v4", "mix_v5"):
            model.set_adapter(tag)
            ctx = contextlib.nullcontext()
            active_label = tag
        else:
            raise SystemExit(f"unknown tag {tag!r} (expect base|mix_v2|mix_v3|mix_v4|mix_v5)")
        with ctx:
            print(f"[harness_v3:{tag}] adapter active = {active_label}", flush=True)
            tag_dir = runs_dir / tag
            tag_dir.mkdir(parents=True, exist_ok=True)
            done = 0
            for i, tid in enumerate(ids):
                outp = tag_dir / f"{tid}.json"
                if outp.exists():
                    done += 1
                    continue
                md = (TASKS_DIR / f"{tid}.md").read_text(encoding="utf-8")
                msgs = [{"role": "system", "content": SYS}, {"role": "user", "content": md}]
                max_new = max_new_for_level(level_by_id.get(tid))
                raw, hit_cap = gen(msgs, max_new=max_new)
                parsed = extract_json(raw)
                if parsed is None:
                    parsed = {"id": tid, "behavior": "", "actions": [], "netlist": {}, "_raw": raw[:2000],
                              "_parseFailed": True, "_truncated": bool(hit_cap), "_maxNew": max_new}
                else:
                    parsed.setdefault("id", tid)
                    parsed.setdefault("behavior", "generate")
                    parsed.setdefault("actions", [])
                    parsed.setdefault("netlist", {})
                    parsed["_truncated"] = bool(hit_cap)
                    parsed["_maxNew"] = max_new
                outp.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
                done += 1
                PROG.write_text(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "model": tag, "done": done,
                                            "total": len(ids), "current": tid,
                                            "elapsedSec": round(time.time() - t0)}, ensure_ascii=False), encoding="utf-8")
                print(f"[harness_v3:{tag}] {done}/{len(ids)} {tid} parseOk={0 if parsed.get('_parseFailed') else 1} elapsed={round(time.time()-t0)}s", flush=True)
            all_out["results"].setdefault(tag, {})["finishedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
            all_out["results"][tag]["adapter"] = active_label
            all_out["results"][tag]["runsDir"] = str(runs_dir)
            all_out["results"][tag]["maxNewByLevel"] = {"T4/T5": 1200, "other": 800}
            out_report.write_text(json.dumps(all_out, ensure_ascii=False, indent=2), encoding="utf-8")

    PROG.write_text(json.dumps({"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "doneAll": True,
                                "wallMin": round((time.time() - t0) / 60, 2)}, ensure_ascii=False), encoding="utf-8")
    print("ALL_DONE", round((time.time() - t0) / 60, 1), flush=True)


if __name__ == "__main__":
    main()
