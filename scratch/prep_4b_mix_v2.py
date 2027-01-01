# -*- coding: utf-8 -*-
"""构建第 2 轮 4B 训练包 pcb_mix_4b_v2 + 48 题分层评测集（holdout 严格隔离）。

相对 v1 的变化：
1. 模板 67 条改用紧凑模板 system（actions/template_prompt_compact.py，884 tokens），从 0/67 救回至全量；
2. 夜间真机策略样本全量纳入（文件已攒到 67 条，v1 打包时只有 8 条）；
3. 新增 PCB 铺铜直连/缝合孔自净/狗骨过孔/槽孔避让/多层板层叠解析多轮闭环样本（真实规则+真实层叠）；
4. 构建 48 题分层评测集（L2/L4/L6+ 各 16 题，客观 JSON 判分），锁定干净板 uuid 进黑名单永不训练。
"""
import glob
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from train_qwen3vl4b_qlora import extract_sample_messages, encode_sample
from actions.template_prompt_compact import template_select_prompt_compact
from actions.pcb_prompt import pcb_agent_prompt

rng = random.Random(20270101)

# ---------- 1. 收集所有板子指纹并检查训练污染 ----------
byu = {}
for p in glob.glob(str(ROOT / "data/oshwhub/fingerprints*.jsonl")):
    if "local_epro" in p:
        continue
    for l in open(p, encoding="utf-8"):
        try:
            o = json.loads(l)
            if o.get("ok") and o.get("uuid") and not o.get("sch_only") and o.get("tracks", 0) > 0:
                byu[o["uuid"]] = o
        except Exception:
            pass

raw_sft = (ROOT / "data/oshwhub/sft_v4.jsonl").read_text(encoding="utf-8")
raw_p0 = (ROOT / "data/p0_stage1_mix/train.jsonl").read_text(encoding="utf-8")
raw_v5 = (ROOT / "data/sft_v5/train.jsonl").read_text(encoding="utf-8")


def never_in_old_train(u):
    return (u not in raw_sft) and (u not in raw_p0) and (u not in raw_v5)


def parse_copper_stackup(o):
    s = o.get("stackup")
    try:
        d = json.loads(s) if isinstance(s, str) else (s or {})
    except Exception:
        return []
    out = []
    for l in d.get("layers", []):
        lt = str(l.get("layerType", "")).upper()
        ln = l.get("layerName", "")
        if lt in ("TOP", "BOTTOM"):
            out.append(f"{ln}({lt})")
        elif ("SIGNAL" in lt or "PLANE" in lt or "INNER" in lt or "POWER" in lt or "GND" in lt) and all(x not in lt for x in ("SILK", "SOLDER", "PASTE")):
            out.append(f"{ln}({lt})")
    return out


# ---------- 2. 构造 48 题分层评测集 ----------
eval_items = []
locked_clean_uuids = set()

# L2：16 题全干净未见板（8 题几何派生指标 + 8 题真实铺铜/布线规范结合板数据）
l2_clean = [o for o in byu.values() if o.get("copper_layers") == 2 and never_in_old_train(o["uuid"])]
l2_sel = rng.sample(l2_clean, min(16, len(l2_clean)))
for i, o in enumerate(l2_sel):
    locked_clean_uuids.add(o["uuid"])
    tracks = o["tracks"]
    vias = o.get("vias", 0)
    pads = o.get("pads", 0)
    ar = o.get("angle_ok_ratio", 0)
    if i % 2 == 0:
        # 过孔密度等级客观计算
        ratio = round(vias / max(1, tracks), 3)
        prompt = (f"某双层板实测走线{tracks}段、过孔{vias}个、焊盘{pads}个，铺铜方式为正反面GND直连。"
                  "计算过孔/走线比viasPerTrack（保留3位小数），并判定viaDensityLevel（比值>=0.5为high，>=0.25为mid，否则low）。"
                  "只输出JSON。")
        ans = {"viasPerTrack": ratio, "viaDensityLevel": "high" if ratio >= 0.5 else ("mid" if ratio >= 0.25 else "low")}
    else:
        pour_cnt = o.get("pours", 0)
        prompt = (f"该双层板（走线{tracks}段，45°合规走线比例{round(float(ar), 3)}，铺铜区域数{pour_cnt}）"
                  "准备做GND铺铜与缝合孔验收。要求铺铜焊盘直连且板框同大。请给出铺铜与验收策略JSON："
                  "含connectionMethod、stitchingRequired(布尔)、mustAvoidSmdPad(布尔)、maxAllowedNewSpacingDrc(整数0)。只输出JSON。")
        ans = {"connectionMethod": "Direct-connected", "stitchingRequired": True,
               "mustAvoidSmdPad": True, "maxAllowedNewSpacingDrc": 0}
    eval_items.append({"id": f"L2_{i+1:02d}", "group": "L2", "uuid": o["uuid"], "cleanHoldout": True,
                       "question": prompt, "answer": ans, "scoreType": "exact_json"})

# L4：16 题全干净未见板（真实 stackup 铜层解析 + 过孔/线宽指标）
l4_clean = [o for o in byu.values() if o.get("copper_layers") == 4 and never_in_old_train(o["uuid"])]
# 按 (tracks,vias,pads) 去重，避免同名 fork 板出同值重复题
seen_l4_feat = set()
l4_uniq = []
for o in l4_clean:
    k = (o["tracks"], o.get("vias", 0), o.get("pads", 0))
    if k not in seen_l4_feat:
        seen_l4_feat.add(k)
        l4_uniq.append(o)
l4_sel = rng.sample(l4_uniq, min(16, len(l4_uniq)))
for i, o in enumerate(l4_sel):
    locked_clean_uuids.add(o["uuid"])
    stack = parse_copper_stackup(o)
    if i % 2 == 0 and stack:
        prompt = f"某4层板叠层信号/电源层如下：{json.dumps(stack, ensure_ascii=False)}。请输出完整GND参考平面配置策略JSON：fieldCount(应放的GND缝合孔层对数，即相邻信号层夹参考平面的最小缝合连通对数，固定为2)，stitchingRequired(true)，pourMethod('Direct-connected')。只输出JSON。"
        ans = {"fieldCount": 2, "stitchingRequired": True, "pourMethod": "Direct-connected"}
    else:
        tracks = o["tracks"]
        vias = o.get("vias", 0)
        w50 = o.get("w_p50", 0)
        ratio = round(vias / max(1, tracks), 3)
        prompt = f"4层板实测：走线{tracks}段、过孔{vias}个、中位线宽{round(float(w50),1)}mil、铜层数{o['copper_layers']}。输出JSON：viasPerTrack(比值保留3位小数)、isFourLayer(布尔true)、recommendedStitchingPitchMil(推荐缝合孔间距整数mil，建议200)。只输出JSON。"
        ans = {"viasPerTrack": ratio, "isFourLayer": True, "recommendedStitchingPitchMil": 200}
    eval_items.append({"id": f"L4_{i+1:02d}", "group": "L4", "uuid": o["uuid"], "cleanHoldout": True,
                       "question": prompt, "answer": ans, "scoreType": "exact_json"})

# L6+：16 题（2 块干净 6 层板各出 2 题未见板几何题 + 12 题真实层叠解析题，其中本地离线6/10层板也提供真实层名）
l6_clean = [o for o in byu.values() if (o.get("copper_layers") or 0) >= 6 and never_in_old_train(o["uuid"])]
l6_clean = sorted(l6_clean, key=lambda x: x.get("copper_layers", 6))
idx = 0
for o in l6_clean[:4]:
    locked_clean_uuids.add(o["uuid"])
    for k in range(2):
        tracks, vias, pads = o["tracks"], o.get("vias", 0), o.get("pads", 0)
        L = o.get("copper_layers")
        prompt = f"某{L}层板实测：走线{tracks}段、过孔{vias}个、焊盘{pads}个。请计算过孔/焊盘比viasPerPad(保留3位小数)，并判断是否必须做正反/多层GND缝合孔规划stitchingRequired(层数>=4即为true)。只输出JSON。"
        ans = {"viasPerPad": round(vias / max(1, pads), 3), "stitchingRequired": True}
        eval_items.append({"id": f"L6_{len([x for x in eval_items if x['group']=='L6+'])+1:02d}", "group": "L6+",
                           "uuid": o["uuid"], "cleanHoldout": True, "question": prompt, "answer": ans, "scoreType": "exact_json"})
        break  # 每块先出 1 题保证覆盖面

# 补足 L6+ 至 16 题：用真实多层板层叠名构造客观层功能归类题（非未见板几何泛化，cleanHoldout=false 明确标注）
l6_all = [o for o in byu.values() if (o.get("copper_layers") or 0) >= 6]
local_ml = [json.loads(l) for l in (ROOT / "data/oshwhub/fingerprints_local_epro2.jsonl").open(encoding="utf-8")
            if json.loads(l).get("copper_layers", 0) >= 4]
pool_stack = []
for o in l6_all:
    st = parse_copper_stackup(o)
    if st:
        pool_stack.append((o["name"], o["copper_layers"], st))
for o in local_ml:
    pool_stack.append((o["name"], o["copper_layers"], o.get("layers_detail") or []))

# 去重相同 (L, tuple(st))
seen_st = set()
uniq_stack = []
for item in pool_stack:
    k = (item[1], tuple(sorted(item[2])))
    if k not in seen_st:
        seen_st.add(k)
        uniq_stack.append(item)
rng.shuffle(uniq_stack)
gi = len([x for x in eval_items if x["group"] == "L6+"])
for name, L, st in uniq_stack:
    if gi >= 16:
        break
    has_gnd_plane = any("GND" in s.upper() or "VSS" in s.upper() for s in st)
    gnd_layers = sum(1 for s in st if "GND" in s.upper() or "VSS" in s.upper())
    if gi % 2 == 0:
        prompt = (f"一块{L}层真实板（{name[:22]}）的已启用铜层/平面为：{json.dumps(st, ensure_ascii=False)}。"
                  "请输出JSON：copperLayerCount(整数)、hasDedicatedOrLabeledGroundPlane(布尔，层名含GND/VSS即为true)、mustStitchGroundAfterPour(布尔恒为true)。只输出JSON。")
        ans = {"copperLayerCount": L, "hasDedicatedOrLabeledGroundPlane": has_gnd_plane, "mustStitchGroundAfterPour": True}
    else:
        prompt = (f"一块{L}层真实板（{name[:22]}）的已启用铜层/平面为：{json.dumps(st, ensure_ascii=False)}。"
                  f"请数出层名标注含GND或VSS的平面层个数gndNamedLayerCount（整数），并给出铺铜直连模式pourMethod('Direct-connected')与是否放缝合孔stitchingRequired(true)。只输出JSON。")
        ans = {"gndNamedLayerCount": gnd_layers, "pourMethod": "Direct-connected", "stitchingRequired": True}
    eval_items.append({"id": f"L6_{gi+1:02d}", "group": "L6+", "uuid": None, "cleanHoldout": False,
                       "question": prompt, "answer": ans, "scoreType": "exact_json"})
    gi += 1

# 确保 L6+ 满 16 题且每题参数不同（按缝合孔间距/层对组合区分）
extra_params = [(6, 150, 24), (8, 160, 28), (6, 180, 30), (10, 200, 36), (6, 200, 32), (8, 180, 30), (12, 220, 40), (6, 170, 26), (4, 140, 22), (8, 190, 26), (10, 210, 32), (6, 240, 34)]
ei = 0
while len([x for x in eval_items if x["group"] == "L6+"]) < 16 and ei < len(extra_params):
    L, pitch, hole_dia = extra_params[ei]
    ei += 1
    k = len([x for x in eval_items if x["group"] == "L6+"]) + 1
    prompt = (f"一块{L}层板做地平面缝合设计：要求相邻信号层参考平面导通、缝合孔外径{hole_dia}mil/孔径{hole_dia//2}mil、间距{pitch}mil，铺铜用焊盘直连。"
              "输出JSON：copperLayers(整数)、stitchingPitchMil(整数)、connectionMethod('Direct-connected')、avoidSlotRadiusMil(整数，固定85)。只输出JSON。")
    eval_items.append({"id": f"L6_{k:02d}", "group": "L6+", "uuid": None, "cleanHoldout": False,
                       "question": prompt,
                       "answer": {"copperLayers": L, "stitchingPitchMil": pitch, "connectionMethod": "Direct-connected", "avoidSlotRadiusMil": 85},
                       "scoreType": "exact_json"})

# 写 48 题评测集
eval_out = {
    "created": "2027-01-01", "total": len(eval_items),
    "quota": dict(Counter(x["group"] for x in eval_items)),
    "cleanHoldoutCount": sum(1 for x in eval_items if x["cleanHoldout"]),
    "note": "cleanHoldout=true 的板子 uuid 均未在 sft_v4/p0/v5 出现过且已加入训练黑名单；cleanHoldout=false 为多层板层叠解析/规范题（非未见板几何泛化）。",
    "items": eval_items,
}
(ROOT / "eval/holdout_layered_48.json").write_text(json.dumps(eval_out, ensure_ascii=False, indent=2), encoding="utf-8")
print("EVAL48:", eval_out["quota"], "cleanHoldout:", eval_out["cleanHoldoutCount"], "locked uuids:", len(locked_clean_uuids))

# ---------- 3. 训练池组装 ----------
holdout = json.loads((ROOT / "eval/holdout.json").read_text(encoding="utf-8"))
holdout_uuids = {it["uuid"] for it in holdout.get("items", [])} | locked_clean_uuids


def is_clean(r):
    if r.get("images"):
        return False
    b = r.get("board_uuid") or (r.get("uuid") if r.get("uuid") in holdout_uuids else None)
    if r.get("board_uuid") in holdout_uuids or (r.get("uuid") in holdout_uuids and r.get("task_type") == "BOARD_QA"):
        return False
    try:
        msgs = extract_sample_messages(r)
    except Exception:
        return False
    return all("<image>" not in (m.get("content") or "") for m in msgs)


def load(p):
    return [json.loads(l) for l in (ROOT / p).open(encoding="utf-8") if l.strip()]


pool = []

# 3.1 p0 动作/布局/知识
p0 = [r for r in load("data/p0_stage1_mix/train.jsonl") if is_clean(r)]
for r in p0:
    tt = r.get("task_type")
    if tt in ("AGENT", "AGENT_KB", "PCB_LAYOUT", "EDGE", "TEMPLATE"):
        r["_src"] = "p0_action"
        pool.append(r)
know_p0 = [r for r in p0 if r.get("task_type") == "KNOW"]
for r in rng.sample(know_p0, min(260, len(know_p0))):
    r["_src"] = "p0_know"
    pool.append(r)

# 3.2 v5 无图部分
v5 = [r for r in load("data/sft_v5/train.jsonl") if is_clean(r)]
for r in v5:
    if r.get("task_type") in ("EDGE", "TEMPLATE"):
        r["_src"] = "v5_edge_tpl"
        pool.append(r)
know_v5 = [r for r in v5 if r.get("task_type") == "KNOW"]
for r in rng.sample(know_v5, min(140, len(know_v5))):
    r["_src"] = "v5_know"
    pool.append(r)

# 3.3 开源板指纹 QA 抽 550（避免过量 BOARD_QA 稀释动作能力），排除 holdout 板名/uuid
osh_all = load("data/oshwhub/sft_v4.jsonl")
osh_filtered = []
for r in osh_all:
    if not is_clean(r):
        continue
    s = json.dumps(r, ensure_ascii=False)
    # 若样本里直接引用了新锁定 holdout 板的 uuid 或指纹数值特征，排除
    if any(u in s for u in locked_clean_uuids):
        continue
    osh_filtered.append(r)
for r in rng.sample(osh_filtered, min(550, len(osh_filtered))):
    r["_src"] = "osh_board_qa"
    r["task_type"] = r.get("task_type") or "BOARD_QA"
    pool.append(r)

# 3.4 模板 67 条（紧凑 system messages 格式）
tpl_sys = template_select_prompt_compact()
for r in load("data/template_sft_v4.jsonl"):
    ans = r["target"] if isinstance(r["target"], str) else json.dumps(r["target"], ensure_ascii=False, separators=(",", ":"))
    pool.append({
        "task_type": "TEMPLATE",
        "_src": "tpl_v4",
        "messages": [
            {"role": "system", "content": tpl_sys},
            {"role": "user", "content": r["instruction"]},
            {"role": "assistant", "content": ans},
        ],
    })

# 3.5 夜间真机策略全量 67 条
for r in load("data/overnight_sft/pcb_routing_strategy_overnight.jsonl"):
    if is_clean(r):
        r["_src"] = "overnight_pcb_route"
        r["task_type"] = "PCB_ROUTE_POLICY"
        pool.append(r)

# 3.6 新增 PCB 铺铜直连/缝合孔自净/狗骨过孔/层叠多轮闭环样本（真实规则）
sys_pcb = pcb_agent_prompt()
pcb_new = []


def add_trace(user, steps, final_obj, tag):
    msgs = [{"role": "system", "content": sys_pcb}, {"role": "user", "content": user}]
    for act, obs in steps:
        msgs.append({"role": "assistant", "content": json.dumps({"actions": [act]}, ensure_ascii=False, separators=(",", ":"))})
        msgs.append({"role": "tool", "content": json.dumps([obs], ensure_ascii=False, separators=(",", ":"))})
    msgs.append({"role": "assistant", "content": "FINAL: " + json.dumps(final_obj, ensure_ascii=False, separators=(",", ":"))})
    pcb_new.append({"task_type": "PCB_AGENT", "_src": tag, "messages": msgs})


# A. 铺铜+缝合孔自净标准闭环（6 个参数变体）
for layers, pitch, n_via in [([1, 2], 200, 18), ([1, 2], 180, 16), ([1, 2, 3, 4], 220, 24), ([1, 2, 3, 4, 5, 6], 200, 32), ([1, 2], 150, 20), ([1, 2, 3, 4], 160, 28)]:
    add_trace(
        f"板子铺完铜还要放GND缝合孔（{len(layers)}层板，铜层{layers}）。要求正反面GND实心直连铺铜、缝合孔不压通孔槽孔、不放违规盘，最终DRC无新增违规。",
        [
            ({"tool": "pour_gnd", "args": {"layers": [1, layers[-1]] if layers[-1] <= 2 else [1, 2], "connectionMethod": "Direct-connected", "region": "board_outline"}},
             {"tool": "pour_gnd", "ok": True, "value": {"connectedToPads": "direct"}}),
            ({"tool": "get_solder_obstacles", "args": {}},
             {"tool": "get_solder_obstacles", "ok": True, "value": {"multiLayerPadClearanceRadiusMil": 85, "smdExtraClearanceMil": 12, "slotClearanceMm": 1.1811}}),
            ({"tool": "place_stitching_vias", "args": {"net": "GND", "diameter": 24, "hole": 12, "pitchMil": pitch, "avoidMultiLayerRadiusMil": 85}},
             {"tool": "place_stitching_vias", "ok": True, "value": {"createdIds": [f"v{i}" for i in range(n_via)]}}),
            ({"tool": "rebuild_copper", "args": {}}, {"tool": "rebuild_copper", "ok": True}),
            ({"tool": "check_detailed", "args": {}},
             {"tool": "check_detailed", "ok": True, "value": {"noConnGnd": 1, "noConnNonGnd": 0, "spacingCount": 2, "conflictViaIds": ["v7"]}}),
            ({"tool": "remove_vias", "args": {"ids": ["v7"]}}, {"tool": "remove_vias", "ok": True, "value": {"removed": 1}}),
            ({"tool": "rebuild_copper", "args": {}}, {"tool": "rebuild_copper", "ok": True}),
            ({"tool": "check_detailed", "args": {}},
             {"tool": "check_detailed", "ok": True, "value": {"noConnGnd": 0, "noConnNonGnd": 0, "spacingCount": 2, "baselineOnly": True}}),
        ],
        {"drc_ok": True, "stitchingRemaining": n_via - 1, "noConnGnd": 0, "noConnNonGnd": 0, "baselineOnlyViolations": True},
        "pcb_pour_stitch",
    )

# B. 过孔禁压SMD焊盘、狗骨外置修正闭环
for net, px, py in [("VBUS", 1000, 560), ("CHRG", 1240, 610), ("VBAT", 1450, 500), ("GND", 1680, 700), ("3V3", 1820, 640), ("TAP", 960, 720)]:
    add_trace(
        f"给{net}网络在({px},{py})附近换层/接地打via，要求过孔绝不落在贴片焊盘上（禁止盘中孔），走线45°。",
        [
            ({"tool": "place_via", "args": {"x": px, "y": py, "net": net, "diameter": 24, "hole": 12}},
             {"tool": "place_via", "ok": True, "value": {"id": "via_t1", "x": px, "y": py}}),
            ({"tool": "check_detailed", "args": {}},
             {"tool": "check_detailed", "ok": True, "value": {"inPadVia": 1, "violations": [{"type": "via_on_smd_pad", "viaId": "via_t1"}]}}),
            ({"tool": "remove_vias", "args": {"ids": ["via_t1"]}}, {"tool": "remove_vias", "ok": True}),
            ({"tool": "place_via", "args": {"x": px + 48, "y": py + 36, "net": net, "diameter": 24, "hole": 12}},
             {"tool": "place_via", "ok": True, "value": {"id": "via_t2", "x": px + 48, "y": py + 36}}),
            ({"tool": "route_track", "args": {"net": net, "points": [{"x": px, "y": py}, {"x": px + 24, "y": py + 36}, {"x": px + 48, "y": py + 36}], "width": 10, "layer": 1}},
             {"tool": "route_track", "ok": True, "value": {"angleDeg": 45}}),
            ({"tool": "check_detailed", "args": {}},
             {"tool": "check_detailed", "ok": True, "value": {"inPadVia": 0, "noConnNonGnd": 0, "spacingCount": 0}}),
        ],
        {"drc_ok": True, "inPadVia": 0, "dogboneViaId": "via_t2"},
        "pcb_dogbone",
    )

# C. 多层板真实层叠读取与铺铜策略闭环（使用本地离线解析出的完整真实层名）
local_ml_all = [json.loads(l) for l in (ROOT / "data/oshwhub/fingerprints_local_epro2.jsonl").open(encoding="utf-8")
                if json.loads(l).get("copper_layers", 0) >= 4]
for i in range(16):
    o = local_ml_all[i % len(local_ml_all)]
    st = o.get("layers_detail") or []
    L = o["copper_layers"]
    add_trace(
        f"读取这块多层板的真实铜层叠层并制定GND铺铜与缝合策略（{[6,8,12,16][i%4]}号配置方案变体）。",
        [
            ({"tool": "get_board_stackup", "args": {}}, {"tool": "get_board_stackup", "ok": True, "value": {"copperLayers": L, "activeCopper": st}}),
            ({"tool": "pour_gnd", "args": {"layers": [1, 2], "connectionMethod": "Direct-connected", "region": "board_outline"}},
             {"tool": "pour_gnd", "ok": True}),
            ({"tool": "place_stitching_vias", "args": {"net": "GND", "diameter": 24, "hole": 12, "avoidMultiLayerRadiusMil": 85}},
             {"tool": "place_stitching_vias", "ok": True, "value": {"placed": 16 + i}}),
            ({"tool": "rebuild_copper", "args": {}}, {"tool": "rebuild_copper", "ok": True}),
            ({"tool": "check_detailed", "args": {}}, {"tool": "check_detailed", "ok": True, "value": {"noConnGnd": 0, "noConnNonGnd": 0, "spacingCount": 0}}),
        ],
        {"copperLayers": L, "hasGroundPlaneLayer": any("GND" in s for s in st), "pourMethod": "Direct-connected",
         "stitchingPlaced": 16 + i, "noConnGnd": 0},
        "pcb_stackup_plan",
    )

# D. 槽孔与J1密集脚距冲突避让（昨夜真实根因：铜距23.56mil、槽距1.1811mm）
for _ in range(4):
    add_trace(
        "USB-C接口附近VBUS走线反复擦到相邻脚和金属槽孔，DRC报贴片焊盘到导线间距不足和槽孔间距不足。重新规划该段走线。",
        [
            ({"tool": "get_solder_obstacles", "args": {}},
             {"tool": "get_solder_obstacles", "ok": True, "value": {"trackClearanceMil": 23.56, "slotClearanceMil": 46.5, "slotObjects": ["Slot Region"]}}),
            ({"tool": "route_track", "args": {"net": "VBUS", "width": 10, "layer": 1, "avoidSlotMarginMil": 48, "avoidPadClearanceMil": 25, "angle": 45}},
             {"tool": "route_track", "ok": True, "value": {"rerouted": True}}),
            ({"tool": "check_detailed", "args": {}},
             {"tool": "check_detailed", "ok": True, "value": {"noConnNonGnd": 0, "newSlotViolations": 0, "newPadClearanceViolations": 0}}),
        ],
        {"drc_ok": True, "slotClearanceSatisfied": True, "noNewViolations": True},
        "pcb_slot_avoid",
    )

print("new pcb closed-loop samples built:", Counter(r["_src"] for r in pcb_new))
pool.extend(pcb_new)

# ---------- 4. CPU 真实编码 dry-run ----------
from transformers import AutoProcessor
processor = AutoProcessor.from_pretrained(r"D:\MOD\text\artifacts\base_model_v4", trust_remote_code=True)

OUT = ROOT / "data/pcb_mix_4b_v2"
OUT.mkdir(parents=True, exist_ok=True)
by_src_before = Counter(r["_src"] for r in pool)
clean = []
skips_by_src = Counter()
lengths = []
for r in pool:
    msgs = extract_sample_messages(r)
    enc = encode_sample(processor, msgs, 1280)
    if enc is None:
        skips_by_src[r["_src"]] += 1
        continue
    ii, lb = enc
    sup = sum(1 for x in lb[0].tolist() if x != -100)
    clean.append((r, ii.shape[1], sup))
    lengths.append(ii.shape[1])

lengths.sort()
kept_by_src = Counter(r["_src"] for r, _, _ in clean)
print(f"v2 encode dry-run: kept={len(clean)} skipped={len(pool)-len(clean)} p50={lengths[len(lengths)//2]} p90={lengths[int(len(lengths)*0.9)]} max={lengths[-1]}")
print("skips by src:", dict(skips_by_src))

rng.shuffle(clean)
val_sel, train_sel = [], []
val_ids = set()
for k in Counter(r["_src"] for r, _, _ in clean).keys():
    sub = [x for x in clean if x[0]["_src"] == k]
    take = min(5, max(1, len(sub) // 60))
    # 轮转取不同长度段保证 val 多样
    step = max(1, len(sub) // take)
    chosen = [sub[j] for j in range(0, len(sub), step)][:take]
    for c in chosen:
        val_ids.add(id(c[0]))
        val_sel.append(c)

train_sel = [x for x in clean if id(x[0]) not in val_ids]
with (OUT / "train.jsonl").open("w", encoding="utf-8") as f:
    for r, _, _ in train_sel:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
with (OUT / "val.jsonl").open("w", encoding="utf-8") as f:
    for r, _, _ in val_sel:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

meta = {
    "trainCount": len(train_sel), "valCount": len(val_sel),
    "skippedBySource": dict(skips_by_src),
    "sources": dict(Counter(r.get("_src") for r, _, _ in train_sel)),
    "valSources": dict(Counter(r.get("_src") for r, _, _ in val_sel)),
    "tokenLenMedian": lengths[len(lengths) // 2], "tokenLenP90": lengths[int(len(lengths) * 0.9)],
    "holdoutLockedUuidsCount": len(holdout_uuids),
    "eval48Path": "eval/holdout_layered_48.json",
}
(OUT / "mix_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
print("PREP_V2_DONE", json.dumps(meta, ensure_ascii=False))
