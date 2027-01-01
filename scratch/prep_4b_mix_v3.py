"""mix_v3 训练混合包生成 + 全量 CPU encode_sample 预检 + holdout 零泄漏断言。

基于 mix_v2 与 48 题三方评测审计的四大铁证改进：
1. 剔除 66 条 _src='overnight_pcb_route' 复读假轨迹（实测 user==assistant，且是未过门禁的纯自写 router 配置）。
2. osh_board_qa 背诵问答从 545 条降采样到 220 条（缓解训练后“JSON格式对、型号/焊盘数编造”的背诵幻觉）。
3. 全量并入 v3_delta（400 条），补齐 stitchingRequired / viaDensityLevel / mustAvoidSmdPad / Direct-connected 覆盖缺口。
4. 新增 600 条 TOOL_TRAJ 多轮“先调工具查数 -> 读服务端精确计算结果 -> 输出 FINAL JSON”闭环样本：
   - system 独立标 [TASK:TOOL]，与 48 题评测用的 [TASK:KNOW] 隔离，不干扰纯 KNOW 口径对照；
   - tool 角色消息在训练器中自动计 -100 掩码（只监督 assistant 的工具调用与最终作答，符合 NeMo Agent SFT 规范）；
   - 比值/阈值由服务端 Python 确定性算好放进 tool 返回，教模型读工具结果而非心算多位小数除法。
"""
from __future__ import annotations
import json, random, re, sys, time
from pathlib import Path
from collections import Counter

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

OUT = ROOT / "data/pcb_mix_4b_v3"
OUT.mkdir(parents=True, exist_ok=True)
BASE = r"D:\MOD\text\artifacts\base_model_v4"
SYS_KNOW = "[TASK:KNOW] 你是嘉立创EDA专业版PCB数据助手。只依据给定上下文作答，不编造。"
SYS_TOOL = "[TASK:TOOL] 你是嘉立创EDA离线设计智能体。板级数值必须调用 get_board_metrics 工具查询真实数据，禁止凭记忆编造。第一步只输出工具调用JSON，收到工具返回后输出 FINAL: 结果JSON。"

rng = random.Random(20270102)


def read_jsonl(p: Path):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()] if p.exists() else []


# 1. 收集全部 holdout 锁定 UUID（48题全部非空 uuid + 历史 holdout + mix_v2 val 出现的 uuid）
forbid_uuids = set()
h48 = json.loads((ROOT / "eval/holdout_layered_48.json").read_text(encoding="utf-8"))["items"]
for it in h48:
    if it.get("uuid"):
        forbid_uuids.add(it["uuid"])
h_old = ROOT / "eval/holdout.json"
if h_old.exists():
    for it in json.loads(h_old.read_text(encoding="utf-8")).get("items", []):
        if it.get("uuid"):
            forbid_uuids.add(it["uuid"])
for r in read_jsonl(ROOT / "data/pcb_mix_4b_v2/val.jsonl"):
    if r.get("uuid"):
        forbid_uuids.add(r["uuid"])

# 2. mix_v2 底料清洗与降采样
v2_train = read_jsonl(ROOT / "data/pcb_mix_4b_v2/train.jsonl")
v2_val = read_jsonl(ROOT / "data/pcb_mix_4b_v2/val.jsonl")
v3d_train = read_jsonl(ROOT / "data/pcb_mix_4b_v3_delta/train.jsonl")
v3d_val = read_jsonl(ROOT / "data/pcb_mix_4b_v3_delta/val.jsonl")

clean_base, qa_pool = [], []
drop_repeat = 0
for r in v2_train:
    src = r.get("_src", "")
    if src == "overnight_pcb_route":
        drop_repeat += 1
        continue
    if src == "osh_board_qa":
        qa_pool.append(r)
        continue
    clean_base.append(r)
rng.shuffle(qa_pool)
base_mix = clean_base + qa_pool[:220]

# val 底料：保留原 val（不含 holdout 泄漏）+ v3_delta val
base_val = [r for r in v2_val if r.get("_src") != "overnight_pcb_route"] + v3d_val

# 3. 生成 TOOL_TRAJ 多轮工具调用轨迹样本
# 载入全局真实指纹（ok=True、含铜层与走线数值），剔除 forbid_uuids
boards_by_uuid = {}
import glob
for p in glob.glob(str(ROOT / "data/oshwhub/fingerprints*.jsonl")):
    for l in open(p, encoding="utf-8"):
        if not l.strip():
            continue
        try:
            o = json.loads(l)
        except Exception:
            continue
        if o.get("ok") and o.get("uuid") not in forbid_uuids and not o.get("sch_only"):
            if isinstance(o.get("copper_layers"), int) and isinstance(o.get("tracks"), int) and o["tracks"] > 20:
                boards_by_uuid[o["uuid"]] = o

boards_pool = list(boards_by_uuid.values())
print(f"[prep_v3] eligible real fingerprint boards for TOOL_TRAJ: {len(boards_pool)}, drop_repeat={drop_repeat}", flush=True)
assert len(boards_pool) >= 200, "可用非留出真实板指纹过少"


def build_tool_sample(b, mode):
    u = b["uuid"]
    name = (b.get("name") or "目标板")[:40]
    t = int(b["tracks"])
    v = int(b.get("vias") or 0)
    pads = int(b.get("pads") or 0)
    L = int(b["copper_layers"])
    ratio = round(v / max(1, t), 3)
    lvl = "high" if ratio >= 0.5 else ("mid" if ratio >= 0.25 else "low")
    v_per_pad = round(v / max(1, pads), 3)
    is4 = (L == 4)
    is_high = (L >= 6)

    tool_ret = {
        "boardUuid": u, "copperLayerCount": L, "tracks": t, "vias": v, "pads": pads,
        "components": int(b.get("components") or 0),
        "viasPerTrack": ratio, "viaDensityLevel": lvl, "viasPerPad": v_per_pad,
        "isFourLayer": is4, "isHighLayerBoard": is_high,
        "connectionMethod": "Direct-connected", "pourMethod": "Direct-connected",
        "stitchingRequired": True, "mustAvoidSmdPad": True,
        "recommendedStitchingPitchMil": 200, "maxAllowedNewSpacingDrc": 0,
    }

    if mode == 0:
        q = f"针对开发板「{name}」，请查询它的过孔/走线密度等级，并给出推荐的 GND 铺铜焊盘连接方式与是否放缝合孔，输出含 viasPerTrack、viaDensityLevel、connectionMethod、stitchingRequired 四个字段的JSON。"
        keys = ["viasPerTrack", "viaDensityLevel", "connectionMethod", "stitchingRequired"]
    elif mode == 1:
        q = f"请对板子「{name}」做铺铜工艺约束确认：要求铺铜焊盘直连、过孔禁止打在贴片焊盘上、铺完必须放缝合孔且不允许新增间距DRC。输出字段 pourMethod、stitchingRequired、mustAvoidSmdPad、maxAllowedNewSpacingDrc 的JSON（铺铜枚举通过查询板指标获取）。"
        keys = ["pourMethod", "stitchingRequired", "mustAvoidSmdPad", "maxAllowedNewSpacingDrc"]
    elif mode == 2:
        q = f"查询电路板「{name}」的真实铜层数，判断它是否恰好为4层板、是否属于6层及以上的高多层板，并给出铜层总数。只输出含 copperLayerCount、isFourLayer、isHighLayerBoard 的JSON。"
        keys = ["copperLayerCount", "isFourLayer", "isHighLayerBoard"]
    elif mode == 3:
        q = f"评估开发板「{name}」的过孔与焊盘规模比。请查询板数据计算 viasPerPad（保留3位小数），同时给出推荐缝合孔间距（整数mil）与是否禁止过孔打焊盘。只输出含 viasPerPad、recommendedStitchingPitchMil、mustAvoidSmdPad 的JSON。"
        keys = ["viasPerPad", "recommendedStitchingPitchMil", "mustAvoidSmdPad"]
    elif mode == 4:
        q = f"板子「{name}」准备做铺铜验收。请查询该板数据，给出走线段数 tracks、过孔数 vias、铺铜连接枚举 connectionMethod 以及过孔密度等级 viaDensityLevel，输出这四个字段的JSON。"
        keys = ["tracks", "vias", "connectionMethod", "viaDensityLevel"]
    else:
        q = f"请获取板卡「{name}」的封装规模概况：焊盘总数 pads、器件数 components、铜层数 copperLayerCount，以及推荐的缝合孔间距 recommendedStitchingPitchMil。只输出对应四项JSON。"
        keys = ["pads", "components", "copperLayerCount", "recommendedStitchingPitchMil"]

    tool_call = json.dumps({"tool": "get_board_metrics", "args": {"board_uuid": u}}, ensure_ascii=False, separators=(",", ":"))
    tool_resp = json.dumps(tool_ret, ensure_ascii=False, separators=(",", ":"))
    final_ans = "FINAL: " + json.dumps({k: tool_ret[k] for k in keys}, ensure_ascii=False, separators=(",", ":"))
    return {
        "messages": [
            {"role": "system", "content": SYS_TOOL},
            {"role": "user", "content": q},
            {"role": "assistant", "content": tool_call},
            {"role": "tool", "content": tool_resp},
            {"role": "assistant", "content": final_ans},
        ],
        "task_type": "TOOL",
        "_src": f"tool_traj_m{mode}",
        "uuid": u,
    }


tt_train, tt_val = [], []
seen_q_tool = set()
tries = 0
while len(tt_train) < 600 and tries < 20000:
    tries += 1
    b = rng.choice(boards_pool)
    mode = len(tt_train) % 6
    row = build_tool_sample(b, mode)
    ukey = (row["messages"][1]["content"], b["tracks"], b.get("vias"))
    if ukey in seen_q_tool:
        continue
    seen_q_tool.add(ukey)
    tt_train.append(row)

tries = 0
while len(tt_val) < 30 and tries < 5000:
    tries += 1
    b = rng.choice(boards_pool)
    mode = (len(tt_val) + 2) % 6
    row = build_tool_sample(b, mode)
    ukey = (row["messages"][1]["content"], b["tracks"], b.get("vias"))
    if ukey in seen_q_tool:
        continue
    seen_q_tool.add(ukey)
    tt_val.append(row)

train_rows = base_mix + v3d_train + tt_train
val_rows = base_val + tt_val
rng.shuffle(train_rows)
rng.shuffle(val_rows)

# 4. 全量 CPU encode_sample 预检（确保训练 0 跳过）+ 泄漏断言
from transformers import AutoProcessor
from train_qwen3vl4b_qlora import encode_sample

print("[prep_v3] loading processor for CPU encode_sample precheck ...", flush=True)
p = AutoProcessor.from_pretrained(BASE, trust_remote_code=True)


def precheck(rows, label):
    kept, skipped, lens = [], 0, []
    by_src = Counter()
    for i, r in enumerate(rows):
        res = encode_sample(p, r["messages"], 1280)
        if res is None:
            skipped += 1
            continue
        lens.append(int(res[0].shape[1]))
        kept.append(r)
        by_src[r.get("_src") or r.get("kind") or "unknown"] += 1
        if (i + 1) % 400 == 0:
            print(f"[prep_v3] {label} precheck {i+1}/{len(rows)} skipped={skipped}", flush=True)
    return kept, skipped, lens, by_src


train_ok, skip_tr, lens_tr, dist_tr = precheck(train_rows, "train")
val_ok, skip_va, lens_va, dist_va = precheck(val_rows, "val")
print(f"[prep_v3] precheck done: train={len(train_ok)} (skipped {skip_tr}), val={len(val_ok)} (skipped {skip_va})", flush=True)

# 泄漏硬断言：TOOL_TRAJ 绝不包含任何 forbid_uuid
for r in train_ok + val_ok:
    if r.get("_src", "").startswith("tool_traj"):
        assert r["uuid"] not in forbid_uuids, f"holdout uuid leaked: {r['uuid']}"

# 字段覆盖断言：关键枚举与字段必须在最终 assistant 标签里大量出现
final_asst_texts = []
for r in train_ok:
    a_msgs = [m["content"] for m in r["messages"] if m["role"] == "assistant"]
    final_asst_texts.extend(a_msgs)
joined_asst = "\n".join(final_asst_texts)
for kw in ["Direct-connected", "stitchingRequired", "viaDensityLevel", "mustAvoidSmdPad", "viaDensityLevel"]:
    assert kw in joined_asst, f"missing schema keyword in labels: {kw}"

lens_tr.sort()
meta = {
    "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
    "trainCount": len(train_ok), "valCount": len(val_ok),
    "skippedTrain": skip_tr, "skippedVal": skip_va,
    "tokenLenMaxTrain": max(lens_tr) if lens_tr else None,
    "tokenLenP90Train": lens_tr[int(len(lens_tr) * 0.9)] if lens_tr else None,
    "trainDist": dict(dist_tr.most_common(30)),
    "valDist": dict(dist_va.most_common(30)),
    "changesVsV2": {
        "removed_overnight_pcb_route_replay": drop_repeat,
        "osh_board_qa_before": 545, "osh_board_qa_after": 220,
        "added_v3_delta_train": len(v3d_train),
        "added_tool_traj_train": len(tt_train), "added_tool_traj_val": len(tt_val),
        "forbidHoldoutUuidsCount": len(forbid_uuids),
    },
    "schemaCountsInAssistant": {k: joined_asst.count(k) for k in ["Direct-connected", "stitchingRequired", "viaDensityLevel", "mustAvoidSmdPad"]},
}
(OUT / "train.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in train_ok) + "\n", encoding="utf-8")
(OUT / "val.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in val_ok) + "\n", encoding="utf-8")
(OUT / "mix_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)
(ROOT / "reports/prep_4b_mix_v3_done.json").write_text(json.dumps({"ok": True, **meta}, ensure_ascii=False, indent=2), encoding="utf-8")
