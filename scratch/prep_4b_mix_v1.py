import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from train_qwen3vl4b_qlora import extract_sample_messages, encode_sample

OUT = ROOT / "data/pcb_mix_4b_v1"
OUT.mkdir(parents=True, exist_ok=True)

holdout = json.loads((ROOT / "eval/holdout.json").read_text(encoding="utf-8"))
holdout_uuids = {it["uuid"] for it in holdout.get("items", [])}
print("holdout uuids to exclude:", len(holdout_uuids))


def is_clean(r):
    if r.get("images"):
        return False
    b = r.get("board_uuid") or r.get("uuid")
    if b and b in holdout_uuids:
        return False
    try:
        msgs = extract_sample_messages(r)
    except Exception:
        return False
    for m in msgs:
        if "<image>" in (m.get("content") or ""):
            return False
    return True


def load(p):
    return [json.loads(l) for l in (ROOT / p).open(encoding="utf-8") if l.strip()]


rng = random.Random(20270101)
pool = []

# 1) p0_stage1_mix：高价值 AGENT / AGENT_KB / PCB_LAYOUT / EDGE / TEMPLATE 全取 + KNOW 抽样
p0 = [r for r in load("data/p0_stage1_mix/train.jsonl") if is_clean(r)]
for r in p0:
    tt = r.get("task_type")
    if tt in ("AGENT", "AGENT_KB", "PCB_LAYOUT", "EDGE", "TEMPLATE"):
        r["_src"] = "p0_action"
        pool.append(r)
know_p0 = [r for r in p0 if r.get("task_type") == "KNOW"]
for r in rng.sample(know_p0, min(300, len(know_p0))):
    r["_src"] = "p0_know"
    pool.append(r)

# 2) sft_v5 纯文本无图部分：EDGE / TEMPLATE 全取 + KNOW 抽 150
v5 = [r for r in load("data/sft_v5/train.jsonl") if is_clean(r)]
for r in v5:
    if r.get("task_type") in ("EDGE", "TEMPLATE"):
        r["_src"] = "v5_edge_tpl"
        pool.append(r)
know_v5 = [r for r in v5 if r.get("task_type") == "KNOW"]
for r in rng.sample(know_v5, min(150, len(know_v5))):
    r["_src"] = "v5_know"
    pool.append(r)

# 3) 开源板指纹 QA 抽 700（排除 holdout）
osh = [r for r in load("data/oshwhub/sft_v4.jsonl") if is_clean(r)]
for r in rng.sample(osh, min(700, len(osh))):
    r["_src"] = "osh_board_qa"
    r["task_type"] = r.get("task_type") or "BOARD_QA"
    pool.append(r)

# 4) 模板选择 67 条
for r in load("data/template_sft_v4.jsonl"):
    if is_clean(r):
        r["_src"] = "tpl_v4"
        r["task_type"] = "TEMPLATE"
        pool.append(r)

# 5) 今夜 PCB 真机策略全量
p_st = ROOT / "data/overnight_sft/pcb_routing_strategy_overnight.jsonl"
if p_st.exists():
    for r in [json.loads(l) for l in p_st.open(encoding="utf-8") if l.strip()]:
        if is_clean(r):
            r["_src"] = "overnight_pcb_route"
            r["task_type"] = "PCB_ROUTE_POLICY"
            pool.append(r)

print("raw pool before token filter:", len(pool), Counter(r.get("_src") for r in pool))

# 用 CPU processor 跑真实 encode_sample 做长度过滤与闭环预检
from transformers import AutoProcessor
processor = AutoProcessor.from_pretrained(r"D:\MOD\text\artifacts\base_model_v4", trust_remote_code=True)

clean = []
skips = 0
lengths = []
for r in pool:
    msgs = extract_sample_messages(r)
    enc = encode_sample(processor, msgs, 1280)
    if enc is None:
        skips += 1
        continue
    ii, lb = enc
    sup = sum(1 for x in lb[0].tolist() if x != -100)
    clean.append((r, ii.shape[1], sup))
    lengths.append(ii.shape[1])

lengths.sort()
print(f"after encode_sample check: kept={len(clean)} skipped={skips} "
      f"token len p50={lengths[len(lengths)//2]} p90={lengths[int(len(lengths)*0.9)]} max={lengths[-1]}")

# 分层留出 24 条验证集（按来源轮转取，保证有模板/工具/QA）
rng.shuffle(clean)
by_src = {}
for item in clean:
    by_src.setdefault(item[0]["_src"], []).append(item)
val_sel, train_sel = [], []
for k, lst in by_src.items():
    take = min(5, max(1, len(lst) // 80))
    val_sel.extend(lst[:take])
    train_sel.extend(lst[take:])
train_sel = [x for x in clean if x not in val_sel]

with (OUT / "train.jsonl").open("w", encoding="utf-8") as f:
    for r, _, _ in train_sel:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
with (OUT / "val.jsonl").open("w", encoding="utf-8") as f:
    for r, _, _ in val_sel:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

meta = {
    "trainCount": len(train_sel), "valCount": len(val_sel),
    "skippedLongOrUnsup": skips,
    "sources": dict(Counter(r.get("_src") for r, _, _ in train_sel)),
    "tokenLenMedian": lengths[len(lengths) // 2],
}
(OUT / "mix_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print("PREP_DONE", json.dumps(meta, ensure_ascii=False))
