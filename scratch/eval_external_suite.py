"""外部公开测评题库评测（PCB-Bench SCQ / MMLU EE / CMMLU EE / BFCL simple）。

用法：python scratch/eval_external_suite.py --models base,mix_v1,mix_v2
安全设计：
  - 单进程加载一次底座，PeftModel 按需挂载 adapter 切换，用完释放显存与 CPU 内存；
  - 每 10 题检查一次总控状态 reports/master_pipeline_v3_status.json：
    若总控进入 stage_c_*（准备关采集训练或训练中），立即保存断点退出并释放显存，绝不与训练抢 8GB 显存；
    若系统空闲物理内存 < 2.5GB 同样立即断点保存退出；
  - 支持断点续跑（.partial.json）与已完成整组跳过（final json 存在）。
"""
from __future__ import annotations
import argparse, gc, json, os, re, sys, time
from pathlib import Path
import torch
import transformers
from transformers import AutoProcessor, BitsAndBytesConfig
from peft import PeftModel

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
BASE = r"D:\MOD\text\artifacts\base_model_v4"
ADAPTERS = {
    "mix_v1": str(ROOT / "artifacts/lceda_4b_mix_v1"),
    "mix_v2": str(ROOT / "artifacts/lceda_4b_mix_v2"),
    "mix_v3": str(ROOT / "artifacts/lceda_4b_mix_v3"),
    "mix_v4": str(ROOT / "artifacts/lceda_4b_mix_v4"),
    "mix_v5": str(ROOT / "artifacts/lceda_4b_mix_v5"),
}
SUITE_PATH = ROOT / "eval/external_benchmarks/external_suite.json"
OUT_DIR = ROOT / "reports/external_bench"
OUT_DIR.mkdir(parents=True, exist_ok=True)
STATUS_FILE = ROOT / "reports/master_pipeline_v3_status.json"

STOP_PHASES = {
    "stage_c_stopping_collector_for_train",
    "stage_c_saving_desktop_and_closing_eda",
    "stage_c_waiting_mem_release",
    "stage_c_training_mix_v3",
}


def free_mem_gb():
    import ctypes
    class MEMSTAT(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = MEMSTAT()
    m.dwLength = ctypes.sizeof(MEMSTAT)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / (1024 ** 3)


def should_yield():
    try:
        st = json.loads(STATUS_FILE.read_text(encoding="utf-8"))
        ph = st.get("phase", "")
        if ph in STOP_PHASES:
            return f"master_phase_{ph}"
    except Exception:
        pass
    fg = free_mem_gb()
    if fg < 2.5:
        return f"low_free_mem_{fg:.2f}GB"
    return None


def extract_choice(text: str):
    t = (text or "").strip()
    if not t:
        return None
    # 优先匹配显式 "answer": "B" 或 JSON
    m0 = re.search(r'"answer"\s*:\s*"([A-E])"', t, re.I)
    if m0:
        return m0.group(1).upper()
    t_u = t.upper().strip()
    # 模型只输出单个字母（允许句点/括号/引号包裹）
    clean = re.sub(r'[\s\.\)\(\[\]\"\']+', '', t_u)
    if clean in ("A", "B", "C", "D", "E"):
        return clean
    m1 = re.search(r'(?:答案|ANSWER)\s*(?:IS|是|为|[:：])?\s*([A-E])\b', t_u)
    if m1:
        return m1.group(1)
    m2 = re.findall(r'\b([A-E])\b', t_u)
    if m2:
        return m2[0]
    return None


def extract_json_obj(text: str):
    t = (text or "").strip()
    if t.startswith("```"):
        t = re.sub(r'^```(?:json)?\s*', '', t)
        t = re.sub(r'\s*```$', '', t)
    a = t.find("{")
    b = t.rfind("}")
    if a >= 0 and b > a:
        for cand in (t[a:b + 1], t):
            try:
                v = json.loads(cand)
                if isinstance(v, dict):
                    return v
            except Exception:
                pass
    return None


def val_match(gt_v, pred_v):
    # BFCL possible_answer 里 gt_v 常为候选列表
    if isinstance(gt_v, list):
        if len(gt_v) == 1 and isinstance(gt_v[0], str) and gt_v[0].strip() in ("...", "any", "str", "string"):
            return pred_v is not None
        return any(val_match(x, pred_v) for x in gt_v)
    if isinstance(gt_v, dict):
        return isinstance(pred_v, dict) and all(k in pred_v and val_match(v, pred_v[k]) for k, v in gt_v.items())
    if isinstance(gt_v, bool) or isinstance(pred_v, bool):
        return isinstance(gt_v, bool) and isinstance(pred_v, bool) and gt_v == pred_v
    if isinstance(gt_v, (int, float)) and isinstance(pred_v, (int, float)):
        return abs(float(gt_v) - float(pred_v)) < 1e-3
    if isinstance(gt_v, str) and isinstance(pred_v, str):
        return gt_v.strip().lower() == pred_v.strip().lower()
    return gt_v == pred_v


def judge_item(it, raw):
    if it["kind"] == "choice":
        pred = extract_choice(raw)
        ok = (pred is not None and pred == it["gt"])
        return {"pass": bool(ok), "pred": pred, "gt": it["gt"], "validPred": pred is not None}
    else:
        got = extract_json_obj(raw)
        if not isinstance(got, dict):
            return {"pass": False, "nameMatch": False, "argsMatch": False, "schemaOk": False, "got": None, "gtName": it.get("gt_name"), "gtArgs": it.get("gt_args")}
        name = got.get("name") or got.get("function") or got.get("tool")
        args = got.get("arguments") or got.get("args") or got.get("parameters") or {}
        if not isinstance(args, dict):
            args = {}
        gt_name = it.get("gt_name")
        gt_args = it.get("gt_args") or {}
        name_ok = (name == gt_name) if gt_name else (name in [f["name"] for f in it.get("fn_schemas", [])])
        req_keys = set()
        for f in it.get("fn_schemas", []):
            if f.get("name") == name:
                req_keys = set(f.get("parameters", {}).get("required") or [])
        req_ok = req_keys.issubset(set(args.keys()))
        schema_ok = bool(name_ok and req_ok)
        args_ok = all(k in args and val_match(gv, args[k]) for k, gv in gt_args.items())
        exact_ok = bool(name_ok and args_ok and req_ok)
        return {"pass": exact_ok, "nameMatch": bool(name_ok), "argsMatch": bool(args_ok), "schemaOk": schema_ok,
                "got": got, "gtName": gt_name, "gtArgs": gt_args}


def summarize(details, items):
    # 对齐题目顺序
    imap = {x["id"]: x for x in items}
    det = [d for d in details if d["id"] in imap]
    benches = sorted({it["bench"] for it in items})
    out = {}
    for b in benches:
        sub_d = [d for d in det if d["bench"] == b]
        n = len(sub_d)
        out[b] = {
            "n": n,
            "pass": sum(1 for d in sub_d if d["pass"]),
            "acc": round(sum(1 for d in sub_d if d["pass"]) / n, 4) if n else None,
        }
        if sub_d and sub_d[0].get("kind") == "tool":
            out[b]["nameMatchRate"] = round(sum(1 for d in sub_d if d.get("nameMatch")) / n, 4)
            out[b]["schemaOkRate"] = round(sum(1 for d in sub_d if d.get("schemaOk")) / n, 4)
    n = len(det)
    out["overall"] = {"n": n, "pass": sum(1 for d in det if d["pass"]), "acc": round(sum(1 for d in det if d["pass"]) / n, 4) if n else None}
    return out


def run_model(tag, items, model, proc, gen_fn):
    final_p = OUT_DIR / f"{tag}.json"
    part_p = OUT_DIR / f"{tag}.partial.json"
    if final_p.exists():
        try:
            old = json.loads(final_p.read_text(encoding="utf-8"))
            if len(old.get("details", [])) == len(items) and old.get("complete"):
                print(f"[ext_eval] {tag} already complete, skip.", flush=True)
                return old["summary"]
        except Exception:
            pass
    details = []
    done_ids = set()
    if part_p.exists():
        try:
            pd = json.loads(part_p.read_text(encoding="utf-8"))
            details = pd.get("details", [])
            done_ids = {d["id"] for d in details}
            print(f"[ext_eval] {tag} resuming from {len(done_ids)} done.", flush=True)
        except Exception:
            pass

    t0 = time.time()
    for i, it in enumerate(items):
        if it["id"] in done_ids:
            continue
        # 每 10 题检查礼让条件
        if len(details) % 10 == 0:
            y = should_yield()
            if y:
                part_p.write_text(json.dumps({"tag": tag, "details": details}, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"[ext_eval] {tag} yielding for safety: {y} (done {len(details)}/{len(items)})", flush=True)
                return None
        if it["kind"] == "choice":
            sys_p = "You are an expert electronics and PCB engineering assistant. Follow the user's format instruction strictly."
            max_new = 32
        else:
            sys_p = "You are a function-calling assistant. Output only the JSON function call object."
            max_new = 128
        msgs = [{"role": "system", "content": sys_p}, {"role": "user", "content": it["question"]}]
        raw = gen_fn(msgs, max_new)
        j = judge_item(it, raw)
        details.append({
            "id": it["id"], "bench": it["bench"], "kind": it["kind"],
            "pass": j["pass"], "pred": j.get("pred"), "gt": j.get("gt"),
            "nameMatch": j.get("nameMatch"), "schemaOk": j.get("schemaOk"),
            "raw": raw[:400],
            **({"got": j.get("got")} if it["kind"] == "tool" else {}),
        })
        if (i + 1) % 50 == 0 or len(details) % 50 == 0:
            part_p.write_text(json.dumps({"tag": tag, "details": details}, ensure_ascii=False, indent=2), encoding="utf-8")
            cur_pass = sum(1 for d in details if d["pass"])
            print(f"[ext_eval] {tag} progress {len(details)}/{len(items)} pass={cur_pass} elapsed={time.time()-t0:.0f}s", flush=True)

    summary = summarize(details, items)
    out = {"tag": tag, "complete": True, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
           "wallSec": round(time.time() - t0, 1), "summary": summary, "details": details}
    final_p.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    part_p.unlink(missing_ok=True)
    print(f"[ext_eval] {tag} COMPLETE:", json.dumps(summary, ensure_ascii=False), flush=True)
    return summary


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", default="base,mix_v2")
    args = ap.parse_args()
    tags = [t.strip() for t in args.models.split(",") if t.strip()]

    items = json.loads(SUITE_PATH.read_text(encoding="utf-8"))["items"]
    t0 = time.time()
    cls = getattr(transformers, "Qwen3VLForConditionalGeneration")
    proc = AutoProcessor.from_pretrained(BASE, trust_remote_code=True)
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16)
    model = cls.from_pretrained(BASE, quantization_config=quant, low_cpu_mem_usage=True, device_map={"": "cuda"}, attn_implementation="sdpa")
    model.config.use_cache = True

    need_peft = any(t != "base" for t in tags)
    mounted = []
    for t in tags:
        if t == "base":
            continue
        adp = ADAPTERS.get(t)
        if not adp or not Path(adp, "adapter_model.safetensors").exists():
            print(f"[ext_eval] skip {t}: adapter not found at {adp}", flush=True)
            continue
        if not mounted:
            model = PeftModel.from_pretrained(model, adp, adapter_name=t)
        else:
            model.load_adapter(adp, adapter_name=t)
        mounted.append(t)
    if mounted:
        model.eval()
    run_tags = ["base" if t == "base" else t for t in tags if t == "base" or t in mounted]

    @torch.no_grad()
    def gen(msgs, max_new):
        prompt_str = proc.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)
        enc = proc.tokenizer(prompt_str, return_tensors="pt", add_special_tokens=False).to("cuda")
        out_ids = model.generate(**enc, max_new_tokens=max_new, do_sample=False, use_cache=True,
                                 pad_token_id=proc.tokenizer.eos_token_id)
        return proc.tokenizer.decode(out_ids[0][enc["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    for tag in run_tags:
        if tag != "base":
            model.set_adapter(tag)
            model.eval()
            res = run_model(tag, items, model, proc, gen)
        else:
            with model.disable_adapter():
                res = run_model(tag, items, model, proc, gen)
        # 若因礼让中断退出（res is None 且未生成完整文件），立即释放显存退出
        if res is None:
            break

    del model
    gc.collect()
    torch.cuda.empty_cache()
    print(f"[ext_eval] session finished in {(time.time()-t0)/60:.2f} min, cuda free={torch.cuda.mem_get_info()[0]//1024//1024}MB", flush=True)


if __name__ == "__main__":
    main()
