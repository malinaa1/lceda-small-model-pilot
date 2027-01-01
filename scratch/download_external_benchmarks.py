"""下载并构建外部公开测评题库（与自出 48 题完全独立）。

包含四个外部公开来源：
1. PCB-Bench (ICLR 2026, digailab/PCB-Bench) SCQ 单选题：专家编写的 PCB 布局/布线/设计规则选择题，按子类分层抽 150 题。
2. MMLU electrical_engineering (Hendrycks et al.)：全量 145 题电气工程单选（A-D）。
3. CMMLU electrical_engineering (haonan-li/CMMLU)：中文电气工程，固定种子抽 40 题（A-D）。
4. BFCL v3 simple (Berkeley Function Calling Leaderboard)：通用工具/函数调用公开基准，抽 30 题，按官方 possible_answer 判分。
"""
from __future__ import annotations
import csv, io, json, random, time
from pathlib import Path
import pandas as pd
import requests

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OUT_DIR = ROOT / "eval/external_benchmarks"
OUT_DIR.mkdir(parents=True, exist_ok=True)
H = {"User-Agent": "Mozilla/5.0"}
rng = random.Random(20270103)

# ---------- 1. PCB-Bench SCQ ----------
gh_api = "https://api.github.com/repos/digailab/PCB-Bench/git/trees/main?recursive=1"
tree = requests.get(gh_api, headers=H, timeout=25).json()
scq_paths = [
    t["path"] for t in tree.get("tree", [])
    if t.get("type") == "blob" and ".ipynb_checkpoints" not in t["path"]
    and t["path"].startswith("Task1-Text-Text-QA_evaluation/data/processed/scq/")
    and t["path"].endswith("_scq.jsonl")
]
print(f"[ext_dl] PCB-Bench SCQ files found: {len(scq_paths)}", flush=True)

raw_dir = OUT_DIR / "pcb_bench_scq_raw"
raw_dir.mkdir(parents=True, exist_ok=True)
all_scq = []
for p in scq_paths:
    fname = p.split("/")[-1]
    fp = raw_dir / fname
    if not fp.exists():
        urls_try = [
            "https://gh-proxy.com/https://raw.githubusercontent.com/digailab/PCB-Bench/main/" + p,
            "https://raw.githubusercontent.com/digailab/PCB-Bench/main/" + p,
        ]
        for u_try in urls_try:
            try:
                r = requests.get(u_try, headers=H, timeout=12)
                if r.status_code == 200 and len(r.text) > 20:
                    fp.write_text(r.text, encoding="utf-8")
                    break
            except Exception as e:
                print(f"  retry {fname}: {str(e)[:50]}", flush=True)
        time.sleep(0.15)
    if fp.exists():
        # 从文件名提取难度/主题标签（去掉序号）
        tag = fname.replace("Text-Text_", "").replace("_scq.jsonl", "")
        for l in fp.read_text(encoding="utf-8").splitlines():
            if not l.strip():
                continue
            try:
                o = json.loads(l)
                opts = o.get("options") or []
                ans = o.get("correct_answer")
                letters = [x[0] for x in opts if isinstance(x, list) and len(x) >= 2]
                if o.get("question") and len(letters) >= 4 and ans in letters:
                    all_scq.append({"topic": tag, "question": o["question"], "options": [(x[0], x[1]) for x in opts if isinstance(x, list) and len(x) >= 2], "gt": ans})
            except Exception:
                pass

print(f"[ext_dl] PCB-Bench unique loaded SCQ records: {len(all_scq)}", flush=True)
# 去重（同 question）
seen_q = set()
uniq_scq = []
for o in all_scq:
    qk = o["question"].strip().lower()
    if qk not in seen_q:
        seen_q.add(qk)
        uniq_scq.append(o)
# 按 topic 分组分层抽样 150 题
by_topic = {}
for o in uniq_scq:
    by_topic.setdefault(o["topic"], []).append(o)
for k in by_topic:
    rng.shuffle(by_topic[k])
selected_pcb = []
topics_sorted = sorted(by_topic.keys())
idx_round = 0
while len(selected_pcb) < 150:
    added = 0
    for t in topics_sorted:
        arr = by_topic[t]
        if idx_round < len(arr) and len(selected_pcb) < 150:
            selected_pcb.append(arr[idx_round])
            added += 1
    if added == 0:
        break
    idx_round += 1

pcb_items = []
for i, o in enumerate(selected_pcb):
    opt_txt = "\n".join(f"{L}. {txt}" for L, txt in o["options"])
    q = f"{o['question']}\n\n{opt_txt}\n\nAnswer with the single correct option letter (A, B, C, D, or E) only."
    pcb_items.append({"id": f"pcb_{i}", "bench": "PCB-Bench SCQ (ICLR2026)", "kind": "choice", "question": q, "gt": o["gt"], "meta_topic": o["topic"]})

# ---------- 2. MMLU EE (145) ----------
mmlu_fp = OUT_DIR / "mmlu_electrical_engineering.parquet"
pm = mmlu_fp.read_bytes() if mmlu_fp.exists() else b""
if len(pm) < 5000:
    for _ in range(5):
        pm = requests.get("https://hf-mirror.com/datasets/cais/mmlu/resolve/main/electrical_engineering/test-00000-of-00001.parquet", headers=H, timeout=25).content
        if len(pm) >= 5000:
            mmlu_fp.write_bytes(pm)
            break
        time.sleep(1.5)
assert len(pm) >= 5000, f"MMLU parquet download failed size={len(pm)}"
df_m = pd.read_parquet(io.BytesIO(pm))
mmlu_items = []
L4 = ["A", "B", "C", "D"]
for i, r in df_m.iterrows():
    ch = [str(x) for x in r["choices"]]
    ans_idx = int(r["answer"])
    gt = L4[ans_idx]
    opt_txt = "\n".join(f"{L4[j]}. {ch[j]}" for j in range(len(ch)))
    q = f"{r['question']}\n\n{opt_txt}\n\nAnswer with the single correct option letter (A, B, C, or D) only."
    mmlu_items.append({"id": f"mmlu_{i}", "bench": "MMLU electrical_engineering", "kind": "choice", "question": q, "gt": gt})

# ---------- 3. CMMLU EE (40) ----------
rc = requests.get("https://raw.githubusercontent.com/haonan-li/CMMLU/master/data/test/electrical_engineering.csv", headers=H, timeout=20)
(OUT_DIR / "cmmlu_electrical_engineering.csv").write_bytes(rc.content)
txt_c = rc.content.decode("utf-8-sig")
rows_c = list(csv.DictReader(io.StringIO(txt_c)))
rng.shuffle(rows_c)
cmmlu_items = []
for i, r in enumerate(rows_c[:40]):
    q = (f"{r['Question']}\n\nA. {r['A']}\nB. {r['B']}\nC. {r['C']}\nD. {r['D']}\n\n"
         "请只输出正确选项的单个字母（A、B、C 或 D），不要输出任何其它文字。")
    cmmlu_items.append({"id": f"cmmlu_{i}", "bench": "CMMLU electrical_engineering (中文)", "kind": "choice", "question": q, "gt": str(r["Answer"]).strip().upper()})

# ---------- 4. BFCL v3 simple (30) ----------
bf_url = "https://hf-mirror.com/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/resolve/main/BFCL_v3_simple.json"
ans_url = "https://hf-mirror.com/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard/resolve/main/possible_answer/BFCL_v3_simple.json"
rb = requests.get(bf_url, headers=H, timeout=25)
(OUT_DIR / "BFCL_v3_simple.json").write_bytes(rb.content)
bf_rows = [json.loads(l) for l in rb.text.splitlines() if l.strip()]
ra = requests.get(ans_url, headers=H, timeout=25)
print(f"[ext_dl] BFCL answers status={ra.status_code} size={len(ra.content)}", flush=True)
if ra.status_code == 200:
    ans_map = {}
    for l in ra.text.splitlines():
        if l.strip():
            o = json.loads(l)
            # 官方答案文件键可能是 id 或直接就是 id 值
            aid = o.get("id") or next(iter(o.keys()))
            ans_map[aid] = o.get("ground_truth") if o.get("ground_truth") is not None else (o.get(aid) if aid != "id" else None)
            if len(ans_map) == 1:
                print("  sample answer record:", json.dumps(o, ensure_ascii=False)[:400], flush=True)
else:
    ans_map = {}

# 过滤出已有官方答案的记录
valid_bf = [r for r in bf_rows if r.get("id") in ans_map and ans_map[r["id"]]]
if not valid_bf:
    print("[ext_dl] WARNING: official BFCL answer map empty; using schema check fallback", flush=True)
    valid_bf = [r for r in bf_rows if r.get("function") and len(r["function"]) == 1]

rng.shuffle(valid_bf)
bf_items = []
for i, r in enumerate(valid_bf[:30]):
    fns = r["function"]
    qs = r["question"]
    uq = qs[0][0]["content"] if isinstance(qs, list) and qs and isinstance(qs[0], list) else str(qs)
    tools_desc = json.dumps(fns, ensure_ascii=False)
    gt_entry = ans_map.get(r["id"])
    # 官方 possible_answer 里 ground_truth 常是 [{"func": {"arg": [val1, val2]}}]
    gt_list = None
    if isinstance(gt_entry, list) and gt_entry:
        gt_list = gt_entry[0]
    elif isinstance(gt_entry, dict):
        gt_list = gt_entry
    q = (f"Available functions:\n{tools_desc}\n\nUser request: {uq}\n\n"
         f"Call the most appropriate function. Output ONLY a compact JSON object in the form "
         f"{{\"name\": \"function_name\", \"arguments\": {{...}}}} with no extra text.")
    bf_items.append({"id": f"bfcl_{i}", "bench": "BFCL v3 simple (工具调用)", "kind": "tool", "question": q,
                     "gt_name": gt_list and next(iter(gt_list.keys())), "gt_args": gt_list and next(iter(gt_list.values())),
                     "fn_schemas": fns})

suite = pcb_items + mmlu_items + cmmlu_items + bf_items
(OUT_DIR / "external_suite.json").write_text(json.dumps({
    "createdAt": time.strftime("%Y-%m-%d %H:%M:%S"),
    "seed": 20270103,
    "counts": {"PCB-Bench SCQ": len(pcb_items), "MMLU EE": len(mmlu_items), "CMMLU EE": len(cmmlu_items), "BFCL simple": len(bf_items), "total": len(suite)},
    "sources": {
        "PCB-Bench": "https://github.com/digailab/PCB-Bench (ICLR 2026)",
        "MMLU EE": "https://huggingface.co/datasets/cais/mmlu (electrical_engineering)",
        "CMMLU EE": "https://github.com/haonan-li/CMMLU (electrical_engineering)",
        "BFCL": "https://huggingface.co/datasets/gorilla-llm/Berkeley-Function-Calling-Leaderboard (BFCL_v3_simple)",
    },
    "items": suite,
}, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"ok": True, "counts": {"PCB-Bench": len(pcb_items), "MMLU": len(mmlu_items), "CMMLU": len(cmmlu_items), "BFCL": len(bf_items)}, "total": len(suite), "bfcl_gt_matched": len(valid_bf)}, ensure_ascii=False), flush=True)
