"""[TASK:DRAW] 轨迹录制（基于 build_traj_v2 改造）。

两种样本：
1. full    —— 整板一镜到底：user 需求（名称+摘要+器件清单） → [可选 KB 轮 get_component_spec] →
               place_symbol × N → attach_port/connect_pins/add_wire × M → read_schematic_netlist(compact=true)
               → run_sch_drc → FINAL。仅动作数 ≤ full-max-actions 的小板在 1280 预算内放得下。
2. segment —— 大板按动作序列切片（每片 ≤ seg-max-actions）：user 给「第 i/n 段 + 当前画布状态 + 本段涉及器件/网络」，
              真实执行本段动作 → 回读（末段加 DRC）→ FINAL。整变体事务闸：最后一段结束整板回读必须与期望 100% 相等，
              否则该变体全部段落进 *_failed.jsonl。

系统提示词以 [TASK:DRAW] 开头，与 [TASK:AGENT]/[TASK:KNOW]/[TASK:TOOL] 隔离；提示词刻意压缩以适配 max_len=1280。
入训闸门：整板/本段回读无错网、无失败动作；full 与末段还需 DRC 有效档通过（drc_summary.ok_effective）。
超预算样本进 *_overlen.jsonl，失败样本进 *_failed.jsonl，绝不进训练。

用法：
  python scratch/build_draw_traj.py --sid <sid> [--mode both|full|segment] [--limit N] [--max-var 3]
      [--full-max-actions 12] [--seg-max-actions 8] [--kb-prob 0.35] [--rename-aug 0]
      [--out data/draw_traj.jsonl] [--append] [--dry-run]
注意：真机模式独占 EDA 桌面 —— 运行前必须确认采集 worker 已停。
预算实测（真实 tokenizer，1280 上限）：full 8 动作 1003–1018 tok 可入训；13 动作 1392–1449 超；
segment ≤8 动作时 213/213 段 ≤1260（含 KB 轮）。27 模板变体（19×3）全量约 216 条样本。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scratch") not in sys.path:
    sys.path.insert(0, str(ROOT / "scratch"))

LIB = ROOT / "template" / "library"
TOKENIZER_DIR = Path(r"D:\MOD\text\artifacts\base_model_v4")
PLACE_CHUNK = 6
CONN_CHUNK = 4
MAIN_PREFIXES = ("U", "IC", "Q", "M", "MOD", "MCU", "OP", "A")
GND_NETS = ("GND", "AGND", "PGND", "DGND")

SYS_DRAW = (
    "[TASK:DRAW] 你是嘉立创EDA专业版绘图助手：读中文需求与器件清单，在空原理图上用JSON动作放件接线。"
    '每轮只输出 {"actions":[{"tool":"<动作>","args":{...}}]}（≤6个），服务端真实执行并在 tool 消息返回结果与回读。'
    "动作：place_symbol(lcsc,designator,x,y[,rotation])、attach_port(designator,pin,net_name,style=power|gnd)、"
    "connect_pins(a_designator,a_pin,b_designator,b_pin,net)、add_wire(net,points)、add_power_port(net_name,style,x,y)、"
    "read_schematic_netlist(compact=true)、run_sch_drc()、get_component_spec(lcsc)、search_component(query)。"
    '流程：放件→逐脚接网络→回读→DRC→输出 FINAL: {"netlist_ok":true,"behavior":"generate"}。单位10mil，图框 x∈[0,1170] y∈[0,825]。'
)

USER_DRAW_TPLS = (
    "需求：{name}。{summary}\n器件清单：\n{bom}\n画布已清空：放件接线，回读网表并跑 DRC，确认后输出 FINAL。",
    "请在空原理图画出「{name}」：{summary}\n器件清单：\n{bom}\n每脚接对网络、无悬空错连；回读并 run_sch_drc 后输出 FINAL。",
    "设计任务：{name}\n{summary}\n器件清单：\n{bom}\n直接开始放置与接线，检查 DRC 后输出 FINAL。",
)

USER_SEG_TPLS = (
    "「{name}」分段绘制 第{i}/{n}段：{summary}\n当前画布：已放 {placed} 个器件、已连通 {conn} 个引脚。"
    "本段对 {des} 执行 {k} 个动作，涉及网络 {nets}。\n相关器件：\n{bom}\n本段完成后回读网表{tail}，输出 FINAL。",
    "继续画「{name}」第 {i}/{n} 段（{summary}）。已放 {placed} 个器件、已连通 {conn} 个引脚；"
    "本段：{des}，{k} 个动作，网络 {nets}。\n相关器件：\n{bom}\n做完回读网表{tail}并输出 FINAL。",
)


def jcompact(o) -> str:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


def _snap5(v: float) -> int:
    return int(round(v / 5.0)) * 5


def decor_spec(tpl: dict, plan: dict) -> dict:
    """图面装饰几何：虚线分区框 + 标题 + 说明文字（纯函数，可单测）。"""
    from actions import pin_table
    xs, ys = [], []
    for p in plan.get("places") or []:
        a = p.get("arguments") or p
        x, y = float(a["x"]), float(a["y"])
        xs.append(x); ys.append(y)
        for q in pin_table.pins_of(a["lcsc"], int(x), int(y), int(a.get("rotation") or 0)) or []:
            xs.append(q["x"]); ys.append(q["y"])
    left = max(0, _snap5(min(xs) - 100))
    right = min(1170, _snap5(max(xs) + 100))
    bottom = max(0, _snap5(min(ys) - 110))
    top = min(825, _snap5(max(ys) + 110))
    title = str(tpl.get("name") or tpl.get("id") or "").strip() or "电路"
    summary = str(tpl.get("summary") or "").strip()
    if not summary or summary.startswith("由 "):
        nets = tpl.get("nets") or {}
        note = f"器件 {len(tpl.get('bom') or [])} · 网络 {len(nets)} · 引脚 {sum(len(v) for v in nets.values())}"
    else:
        note = summary
    return {
        "box": [left, top, right - left, top - bottom],
        "tx": left + 15, "ty": min(815, top + 35), "title": title,
        "nx": left + 15, "ny": max(10, bottom - 45), "note": note,
    }


_DECOR_JS = r"""
const a = __CLI__.args || {};
const out = {rect: false, title: false, note: false};
try {
  const r = await eda.sch_PrimitiveRectangle.create(a.box[0], a.box[1], a.box[2], a.box[3], 0, 0, '#6B7280', 'none', 2, 1);
  out.rect = !!r;
} catch (e) { out.rectErr = String(e).slice(0, 160); }
try {
  const t = await eda.sch_PrimitiveText.create(a.tx, a.ty, a.title, 0, '#111827', 'Microsoft YaHei', 22, true, false, false, 1);
  out.title = !!t;
} catch (e) { out.titleErr = String(e).slice(0, 160); }
try {
  const n = await eda.sch_PrimitiveText.create(a.nx, a.ny, a.note, 0, '#1F2937', 'Microsoft YaHei', 16, false, false, false, 1);
  out.note = !!n;
} catch (e) { out.noteErr = String(e).slice(0, 160); }
return out;
"""


def _is_main(designator: str) -> bool:
    s = designator.upper()
    return any(s.startswith(p) for p in MAIN_PREFIXES) and not s.startswith("LED")


def format_bom_lines(bom: list[dict]) -> list[str]:
    """器件清单行：主器件（U/Q/M…）在前，其余按位号排；含位号/LCSC/型号值/角色/封装。"""
    ordered = sorted(bom, key=lambda b: (0 if _is_main(str(b.get("designator", ""))) else 1, str(b.get("designator", ""))))
    lines = []
    for b in ordered:
        role = f"，{b['role']}" if b.get("role") else ""
        fp = f"，封装 {b['footprint']}" if b.get("footprint") else ""
        lines.append(f"- {b.get('designator', '')}: {b.get('lcsc', '')} {b.get('value', '')}{role}{fp}")
    return lines


def build_draw_user_prompt(tpl: dict, style: int = 0) -> str:
    t = USER_DRAW_TPLS[int(style) % len(USER_DRAW_TPLS)]
    return t.format(
        name=str(tpl.get("name", "")).strip() or "未命名电路",
        summary=str(tpl.get("summary", "")).strip()[:300],
        bom="\n".join(format_bom_lines(tpl.get("bom", []))),
    )


def touched_pins_and_des(actions: list[dict]) -> tuple[set[str], set[str]]:
    pins: set[str] = set()
    des: set[str] = set()
    for a in actions:
        act = a.get("action")
        arg = a.get("arguments", {}) or {}
        if act in ("attach_port", "label_pin") and arg.get("designator") and arg.get("pin") is not None:
            d = str(arg["designator"])
            pins.add(f"{d}.{arg['pin']}")
        elif act == "connect_pins":
            for dk, pk in (("a_designator", "a_pin"), ("b_designator", "b_pin")):
                if arg.get(dk) and arg.get(pk) is not None:
                    pins.add(f"{arg[dk]}.{arg[pk]}")
        for k in ("designator", "a_designator", "b_designator"):
            if arg.get(k):
                des.add(str(arg[k]))
    return pins, des


def _nets_touched(actions: list[dict]) -> list[str]:
    nets = set()
    for a in actions:
        arg = a.get("arguments", {}) or {}
        for k in ("net_name", "net"):
            if arg.get(k):
                nets.add(str(arg[k]))
    return sorted(nets)


def build_segment_prompt(tpl: dict, actions_slice: list[dict], start_state: dict, seg_idx: int,
                         n_seg: int, is_final: bool, style: int = 0) -> str:
    _, des = touched_pins_and_des(actions_slice)
    bom_by_des = {str(b.get("designator", "")): b for b in tpl.get("bom", [])}
    rel_bom = [bom_by_des[d] for d in sorted(des) if d in bom_by_des]
    nets = _nets_touched(actions_slice)
    t = USER_SEG_TPLS[int(style) % len(USER_SEG_TPLS)]
    return t.format(
        name=str(tpl.get("name", "")).strip() or "未命名电路",
        summary=str(tpl.get("summary", "")).strip()[:140],
        i=seg_idx + 1, n=n_seg,
        placed=int(start_state.get("n_placed", 0)), conn=int(start_state.get("n_connected", 0)),
        des="、".join(sorted(des)) or "（见清单）",
        k=len(actions_slice),
        nets="、".join(nets[:6]) if nets else "电源/地",
        bom="\n".join(format_bom_lines(rel_bom)) or "（无）",
        tail="并 run_sch_drc 检查" if is_final else "",
    )


def choose_kb_lcsc(bom: list[dict], seed_str: str, kb_prob: float) -> str | None:
    """按概率选一个非无源主器件查手册卡（确定性：sha1(seed) 取桶）。"""
    if kb_prob <= 0:
        return None
    if int(hashlib.sha1(seed_str.encode()).hexdigest()[:8], 16) % 100 >= int(kb_prob * 100):
        return None
    from actions import component_kb
    for b in bom:
        des = str(b.get("designator", ""))
        if not _is_main(des):
            continue
        lcsc = str(b.get("lcsc", ""))
        if lcsc and component_kb.load_card(lcsc):
            return lcsc
    return None


def pin_map_from_nets(nets: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for net, pins in (nets or {}).items():
        for p in pins:
            out[str(p)] = str(net)
    return out


def pin_map_from_compact(compact_val: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for net, pins in ((compact_val or {}).get("nets") or {}).items():
        for dp in pins:
            out[str(dp)] = str(net)
    return out


def compact_drc_value(value, max_chars: int = 600) -> dict:
    """用于写入轨迹的 DRC 观测：小结果原样保留，大 details 压缩为规则计数，避免撑爆 1280 预算。"""
    if not isinstance(value, dict):
        return {"raw": str(value)[:200]}
    if len(jcompact(value)) <= max_chars:
        return value
    details = value.get("details")
    rules: dict[str, int] = {}
    if isinstance(details, list):
        for d in details:
            rule = str((d or {}).get("rule") if isinstance(d, dict) else "<malformed>") or "<no-rule>"
            rules[rule] = rules.get(rule, 0) + 1
    out = {k: value.get(k) for k in ("passed", "strict", "resultType") if k in value}
    out["detailCount"] = len(details) if isinstance(details, list) else None
    out["ruleCounts"] = rules
    out["detailsOmittedInTrace"] = True
    return out


def _full_mismatch(expected: dict[str, str], actual: dict[str, str]) -> list[str]:
    desigs = {p.split(".", 1)[0] for p in expected}
    fin_rel = {p: n for p, n in actual.items() if p.split(".", 1)[0] in desigs}
    mism = []
    for p in sorted(expected):
        if fin_rel.get(p) != expected[p]:
            mism.append(f"{p}:want {expected[p]} got {fin_rel.get(p)}")
    for p in sorted(fin_rel):
        if p not in expected:
            mism.append(f"{p}:unexpected net {fin_rel[p]}")
    return mism


def check_partial_gate(actual_map: dict[str, str], start_map: dict[str, str], touched: set[str],
                       expected: dict[str, str], is_final: bool) -> tuple[bool, list[str]]:
    """段落闸门：已连引脚零错网 + 本段触碰脚接对 + 前序脚不丢；末段还要求整板与期望完全一致。"""
    mism: list[str] = []
    for p in sorted(actual_map):
        if expected.get(p) != actual_map[p]:
            mism.append(f"{p}:want {expected.get(p)} got {actual_map[p]}")
    for p in sorted(touched):
        if p in expected and actual_map.get(p) != expected[p]:
            msg = f"{p}:want {expected[p]} got {actual_map.get(p)}"
            if msg not in mism:
                mism.append(msg)
    for p in sorted(start_map):
        if actual_map.get(p) != start_map[p]:
            mism.append(f"lost:{p}:had {start_map[p]} now {actual_map.get(p)}")
    if is_final:
        for msg in _full_mismatch(expected, actual_map):
            if msg not in mism:
                mism.append(msg)
    return (not mism), mism


def _bad_drc_summary(reason: str) -> dict:
    return {"ok_effective": False, "ok_strict": False, "reason": reason,
            "floating_allowed": [], "floating_errors": [], "other_rule_counts": {}, "ignored_rules": {}}


def _run_episode(*, run_action, tok_len, tpl: dict, msgs: list[dict], actions: list[dict], include_drc: bool,
                 is_full: bool, is_final: bool, expected: dict[str, str], start_map: dict[str, str],
                 touched: set[str], kb_candidate: str | None, max_len: int, task_id: str,
                 base_meta: dict) -> dict:
    """公共执行器：KB 轮(可选) → 动作分块真实执行 → 回读 → DRC(可选) → 闸门 → FINAL → 预算/KB 摘除。"""
    failed_actions: list[dict] = []

    def push_turn(act_list: list[dict], obs_list: list[str]):
        msgs.append({"role": "assistant", "content": jcompact({"actions": act_list})})
        msgs.append({"role": "tool", "content": "[" + ",".join(obs_list) + "]"})

    kb_pair = None
    kb_used = kb_candidate
    if kb_used:
        kr = run_action("get_component_spec", {"lcsc": kb_used}) or {}
        kobs = jcompact({"tool": "get_component_spec", "ok": bool(kr.get("ok")),
                         "value": kr.get("value") if kr.get("ok") else None})
        kb_pair = (len(msgs), len(msgs) + 1)
        push_turn([{"tool": "get_component_spec", "args": {"lcsc": kb_used}}], [kobs])
        if not kr.get("ok"):
            failed_actions.append({"action": "get_component_spec", "error": "kb not found"})

    # 动作分块：放件每轮 ≤PLACE_CHUNK，其它每轮 ≤CONN_CHUNK；类型切换强制断轮
    i = 0
    while i < len(actions):
        want_place = actions[i].get("action") == "place_symbol"
        limit = PLACE_CHUNK if want_place else CONN_CHUNK
        chunk: list[dict] = []
        while i < len(actions) and len(chunk) < limit and (actions[i].get("action") == "place_symbol") == want_place:
            chunk.append(actions[i])
            i += 1
        acts = [{"tool": a["action"], "args": a.get("arguments", {})} for a in chunk]
        obs = []
        for a in acts:
            r = run_action(a["tool"], a["args"]) or {}
            ok = bool(r.get("ok"))
            item = {"tool": a["tool"], "ok": ok}
            if not ok:
                err = r.get("error")
                msg = err.get("message") if isinstance(err, dict) else str(err)
                item["error"] = str(msg or "")[:110]
                failed_actions.append({"action": a["tool"], "error": item["error"]})
            obs.append(jcompact(item))
        push_turn(acts, obs)

    rr = run_action("read_schematic_netlist", {"compact": True}) or {}
    read_ok = bool(rr.get("ok"))
    compact_val = rr.get("value") if read_ok and isinstance(rr.get("value"), dict) else {}
    push_turn([{"tool": "read_schematic_netlist", "args": {"compact": True}}],
              [jcompact({"tool": "read_schematic_netlist", "ok": read_ok, "value": compact_val})])

    drc_run_ok = False
    drc_val: dict = {}
    if include_drc:
        dr = run_action("run_sch_drc", {}) or {}
        drc_run_ok = bool(dr.get("ok"))
        drc_val = dr.get("value") if drc_run_ok and isinstance(dr.get("value"), dict) else {}
        push_turn([{"tool": "run_sch_drc", "args": {}}],
                  [jcompact({"tool": "run_sch_drc", "ok": drc_run_ok, "value": compact_drc_value(drc_val)})])

    from eval_harness_v3_stage2 import drc_summary
    if include_drc:
        drc_sum = drc_summary(drc_val, set(expected)) if drc_run_ok else _bad_drc_summary("drc_run_failed")
    else:
        drc_sum = {"skipped": True, "reason": "partial_segment_no_drc"}

    actual_map = pin_map_from_compact(compact_val) if read_ok else {}
    if not read_ok:
        mismatch = ["readback_failed"]
    elif is_full:
        mismatch = _full_mismatch(expected, actual_map)
    else:
        _, mismatch = check_partial_gate(actual_map, start_map, touched, expected, is_final)
    if failed_actions:
        mismatch = mismatch + [f"failed_actions={len(failed_actions)}"]
    drc_ok = bool(drc_sum.get("ok_effective")) if include_drc else True
    passed = bool(read_ok and not mismatch and not failed_actions and drc_ok)

    final_obj = {"netlist_ok": bool(passed), "behavior": "generate"}
    msgs.append({"role": "assistant", "content": "FINAL: " + jcompact(final_obj)})

    tokens = int(tok_len(msgs))
    kb_dropped = False
    if tokens > max_len and kb_pair is not None:
        a_i, t_i = kb_pair
        trimmed = msgs[:a_i] + msgs[t_i + 1:]
        n_trim = int(tok_len(trimmed))
        if n_trim <= max_len:
            msgs = trimmed
            tokens = n_trim
            kb_dropped = True
            kb_used = None

    desigs = {p.split(".", 1)[0] for p in expected}
    readback_pins = sum(1 for p in actual_map if p.split(".", 1)[0] in desigs)
    meta = {
        **base_meta,
        "verifier": "eda_pinmap_readback_v2+drc_gate" if include_drc else "eda_pinmap_readback_v2",
        "passed": passed, "tokens": tokens, "max_len": int(max_len),
        "kb_queried": kb_used, "kb_dropped_for_budget": kb_dropped,
        "expected_pins_final": len(expected), "readback_pins": readback_pins,
        "readback_ok": bool(read_ok and not mismatch), "drc": drc_sum,
        "failed_actions": failed_actions[:5], "mismatch": mismatch[:8],
    }
    record = {
        "task_type": "DRAW", "id": task_id, "board_uuid": None,
        "split": "val" if int(hashlib.sha1(task_id.encode()).hexdigest()[:8], 16) % 10 == 0 else "train",
        "images": [], "messages": msgs, "loss_mask": "assistant_only", "meta": meta,
    }
    return {"passed": passed, "overlen": tokens > int(max_len), "tokens": tokens, "record": record,
            "meta": meta, "actual_map": actual_map}


def record_draw_variant(*, run_action, sid, tok_len, tpl: dict, plan: dict, style: int = 0,
                        max_len: int = 1280, kb_prob: float = 0.0, kb_lcsc: str | None = None,
                        renamed: dict | None = None, vid: str | None = None) -> dict:
    """整板 full 轨迹。run_action(action, args) -> {"ok", "value"?, "error"?}；tok_len(messages) -> int。"""
    tid = str(tpl.get("id") or "template")
    vid = vid or f"{tid}#v0"
    task_id = f"draw#{vid}"
    expected = pin_map_from_nets(plan.get("nets") or {})
    actions = list(plan.get("places") or []) + list(plan.get("steps") or [])
    msgs: list[dict] = [
        {"role": "system", "content": SYS_DRAW},
        {"role": "user", "content": build_draw_user_prompt(tpl, style)},
    ]
    kb_cand = kb_lcsc if kb_lcsc is not None else choose_kb_lcsc(tpl.get("bom", []), task_id, kb_prob)
    base_meta = {"sub": "draw_full_v1", "kind": "full", "template": tid, "variant": vid, "style": int(style),
                 "renamed_nets": renamed or {}}
    res = _run_episode(run_action=run_action, tok_len=tok_len, tpl=tpl, msgs=msgs, actions=actions,
                       include_drc=True, is_full=True, is_final=True, expected=expected, start_map={},
                       touched=set(expected), kb_candidate=kb_cand, max_len=max_len, task_id=task_id,
                       base_meta=base_meta)
    return {k: res[k] for k in ("passed", "overlen", "tokens", "record", "meta")}


def record_draw_segment(*, run_action, sid, tok_len, tpl: dict, plan: dict, actions: list[dict],
                        slice_bounds: tuple[int, int], start_map: dict[str, str], seg_idx: int, n_seg: int,
                        is_final: bool, max_len: int = 1280, style: int = 0, renamed: dict | None = None,
                        vid: str | None = None, kb_prob: float = 0.0, kb_lcsc: str | None = None) -> dict:
    """大板切片轨迹：在当前画布（已同步到 slice_bounds[0] 前序状态）上录制 actions[c0:c1]。"""
    tid = str(tpl.get("id") or "template")
    vid = vid or f"{tid}#v0"
    c0, c1 = slice_bounds
    seg = actions[c0:c1]
    task_id = f"drawseg#{vid}#s{seg_idx}"
    expected = pin_map_from_nets(plan.get("nets") or {})
    full_actions = list(plan.get("places") or []) + list(plan.get("steps") or [])
    start_state = {
        "n_placed": sum(1 for a in full_actions[:c0] if a.get("action") == "place_symbol"),
        "n_connected": len(start_map),
    }
    touched, des = touched_pins_and_des(seg)
    rel_bom = [b for b in tpl.get("bom", []) if str(b.get("designator", "")) in des] or tpl.get("bom", [])
    kb_cand = kb_lcsc if kb_lcsc is not None else choose_kb_lcsc(rel_bom, task_id, kb_prob)
    msgs: list[dict] = [
        {"role": "system", "content": SYS_DRAW},
        {"role": "user", "content": build_segment_prompt(tpl, seg, start_state, seg_idx, n_seg, is_final, style)},
    ]
    base_meta = {"sub": "draw_segment_v1", "kind": "segment", "template": tid, "variant": vid, "style": int(style),
                 "renamed_nets": renamed or {}, "seg_idx": seg_idx, "n_seg": n_seg, "is_final": bool(is_final),
                 "action_range": [c0, c1], "touched_pins": len(touched)}
    res = _run_episode(run_action=run_action, tok_len=tok_len, tpl=tpl, msgs=msgs, actions=seg,
                       include_drc=bool(is_final), is_full=False, is_final=bool(is_final), expected=expected,
                       start_map=start_map, touched=touched, kb_candidate=kb_cand, max_len=max_len,
                       task_id=task_id, base_meta=base_meta)
    return res


def list_placeable_templates(lib_dir: Path) -> list[str]:
    tids = []
    for p in sorted(Path(lib_dir).glob("*.json")):
        try:
            t = json.loads(p.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        ver = t.get("verified") or {}
        if not ver.get("placeable") or ver.get("legacy_bench"):
            continue
        if not t.get("bom") or not t.get("nets"):
            continue
        tids.append(p.stem)
    return tids


def build_variants(templates: list[dict], styles: list[int], max_var: int) -> list[dict]:
    """展开变体：vi=0 原名；vi>0 把非地网络改名为 {net}_{vi}（与位号撞名则跳过改名）。"""
    out = []
    for tpl in templates:
        tid = str(tpl.get("id") or "")
        if not tid:
            continue
        for vi in range(max_var):
            t2 = json.loads(json.dumps(tpl, ensure_ascii=False))
            renamed: dict[str, str] = {}
            if vi > 0:
                rmap = {k: f"{k}_{vi}" for k in (t2.get("nets") or {}) if k not in GND_NETS}
                desigs = {str(b.get("designator") or "") for b in (t2.get("bom") or [])}
                if rmap and not ((set(rmap) & desigs) or (set(rmap.values()) & desigs)):
                    from template import binder
                    t2 = binder._apply(t2, rmap)
                    renamed = rmap
            style = styles[vi % len(styles)] if styles else 0
            out.append({"tid": tid, "vid": f"{tid}#v{vi}", "t2": t2, "renamed": renamed, "style": style})
    return out


def segment_bounds(n_actions: int, seg_max: int) -> list[tuple[int, int]]:
    seg_max = max(1, int(seg_max))
    return [(c0, min(c0 + seg_max, n_actions)) for c0 in range(0, n_actions, seg_max)]


def plan_work(templates: list[dict], styles: list[int], max_var: int, mode: str, full_max_actions: int,
              seg_max_actions: int) -> list[dict]:
    """展开录制工作项：full 项整板一条；segment 项每个变体拆成 n_seg 条（按动作序列切片）。"""
    from template import binder
    items: list[dict] = []
    for v in build_variants(templates, styles, max_var):
        plan = binder.bind(v["tid"], template=v["t2"])
        n_act = len(plan["places"]) + len(plan["steps"])
        base = {**v, "plan": plan, "n_actions": n_act}
        if n_act <= full_max_actions and mode in ("full", "both"):
            items.append({**base, "kind": "full"})
        if n_act > full_max_actions and mode in ("segment", "both"):
            bounds = segment_bounds(n_act, seg_max_actions)
            items.append({**base, "kind": "segment", "bounds": bounds})
    return items


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sid", default="e5d77ea3-5b96-47a3-99b1-09d025a2ea26")
    ap.add_argument("--mode", default="both", choices=["full", "segment", "both"])
    ap.add_argument("--limit", type=int, default=0, help="最多跑多少工作项（0=不限）")
    ap.add_argument("--max-var", type=int, default=3)
    ap.add_argument("--styles", default="0,1,2")
    ap.add_argument("--full-max-actions", type=int, default=12,
                    help="动作数≤此值的变体录 full 整板轨迹（实测 1280 预算：8 动作 1004 tok，13 动作 1392 超）")
    ap.add_argument("--seg-max-actions", type=int, default=8,
                    help="segment 模式每段最多动作数（离线实测 8→213 段全 ≤1280，max 1260 含 KB 轮）")
    ap.add_argument("--kb-prob", type=float, default=0.35)
    ap.add_argument("--max-len", type=int, default=1280)
    ap.add_argument("--templates", default="", help="逗号分隔模板白名单")
    ap.add_argument("--rename-aug", type=int, default=0, help="对 vi=0 的 full 正样本离线重命名扩 n 份")
    ap.add_argument("--out", default="data/draw_traj.jsonl")
    ap.add_argument("--append", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="只列出工作项，不碰 EDA")
    args = ap.parse_args(argv)

    styles = [int(x) for x in args.styles.split(",") if x.strip()]
    allow = {x.strip() for x in args.templates.split(",") if x.strip()}
    tids = [t for t in list_placeable_templates(LIB) if not allow or t in allow]
    tids.sort(key=lambda tid: len(json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8")).get("steps") or []))
    templates = [json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8")) for tid in tids]
    items = plan_work(templates, styles, max(1, args.max_var), args.mode, args.full_max_actions, args.seg_max_actions)
    if args.limit:
        items = items[:args.limit]

    if args.dry_run:
        n_full = sum(1 for it in items if it["kind"] == "full")
        n_seg = sum(len(it["bounds"]) for it in items if it["kind"] == "segment")
        for it in items:
            if it["kind"] == "full":
                print(f"[dry] FULL {it['vid']} style={it['style']} actions={it['n_actions']} renamed={len(it['renamed'])}")
            else:
                print(f"[dry] SEG  {it['vid']} style={it['style']} actions={it['n_actions']} "
                      f"segs={len(it['bounds'])} bounds={it['bounds'][:4]}{'...' if len(it['bounds'])>4 else ''}")
        print(f"[dry] templates={len(tids)} work_items={len(items)} full_samples={n_full} segment_samples={n_seg}")
        return 0

    print("!!! 本脚本独占 EDA 桌面：运行前必须确认采集 worker（relogin_dissect_worker.py）已停，且无其它 EDA 写进程 !!!", flush=True)
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(TOKENIZER_DIR))

    def tok_len(msgs):
        s = tok.apply_chat_template(msgs, tokenize=False)
        return len(tok(s, add_special_tokens=False)["input_ids"])

    out_p = ROOT / args.out
    fail_p = out_p.with_name(out_p.stem + "_failed.jsonl")
    over_p = out_p.with_name(out_p.stem + "_overlen.jsonl")
    done_vids: set[str] = set()
    if args.append:
        if out_p.exists():
            for ln in out_p.read_text(encoding="utf-8").splitlines():
                try:
                    rec = json.loads(ln)
                    v = (rec.get("meta") or {}).get("variant")
                    if v:
                        done_vids.add(f"{v}#{rec.get('meta', {}).get('kind', '')}")
                except Exception:  # noqa: BLE001
                    pass
            print(f"[append] 已存在正样本条目标记数={len(done_vids)}，将跳过并追加写入", flush=True)
    else:
        for p in (out_p, fail_p, over_p):
            if p.exists():
                bak = p.with_suffix(p.suffix + f".bak_{time.strftime('%Y%m%d_%H%M%S')}")
                p.rename(bak)
                print(f"备份旧文件 {p.name} -> {bak.name}", flush=True)

    import build_traj_v2 as v2mod
    from actions import executor

    def run_action(action, arguments):
        return executor.execute_action(action, arguments, args.sid)

    def _decorate(tpl_, plan_):
        try:
            spec = decor_spec(tpl_, plan_)
            r = executor.invoke(args.sid, _DECOR_JS, spec, timeout_ms=30000)
            ok = bool(r.get("ok")) and all(bool((r.get("value") or {}).get(k)) for k in ("rect", "title", "note"))
            print(f"  [decor] {'ok' if ok else 'FAIL ' + json.dumps(r, ensure_ascii=False)[:220]}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"  [decor] EXC {type(e).__name__}: {e}", flush=True)

    prog_p = ROOT / "reports" / "draw_traj_progress.json"
    n_pass = n_fail = n_over = n_prep_fail = n_txn_fail = 0
    t0 = time.time()
    open_mode = "a" if args.append else "w"

    def classify(res: dict) -> str:
        if res["passed"] and not res["overlen"]:
            return "pass"
        return "over" if res["passed"] else "fail"

    with out_p.open(open_mode, encoding="utf-8") as fo, fail_p.open(open_mode, encoding="utf-8") as ff, over_p.open(open_mode, encoding="utf-8") as fv:
        for idx, it in enumerate(items):
            vid, kind, tpl, plan = it["vid"], it["kind"], it["t2"], it["plan"]
            done_key = f"{vid}#{kind}"
            if done_key in done_vids:
                print(f"[append-skip] {done_key} 已在正样本文件，跳过", flush=True)
                continue
            tv = time.time()
            print(f"\n=== [{idx+1}/{len(items)}] {kind.upper()} {vid} style={it['style']} actions={it['n_actions']} "
                  f"renamed={len(it['renamed'])} ===", flush=True)

            if kind == "full":
                if not v2mod.clean_board(args.sid):
                    n_prep_fail += 1
                    print("  [prep-fail] 清板失败，跳过", flush=True)
                    continue
                res = record_draw_variant(
                    run_action=run_action, sid=args.sid, tok_len=tok_len, tpl=tpl, plan=plan,
                    style=it["style"], max_len=args.max_len, kb_prob=args.kb_prob,
                    renamed=it["renamed"], vid=vid,
                )
                rec = res["record"]
                rec["meta"]["seconds"] = round(time.time() - tv, 1)
                tag = classify(res)
                line = json.dumps(rec, ensure_ascii=False) + "\n"
                if tag == "pass":
                    fo.write(line); n_pass += 1
                    if args.rename_aug > 0 and not it["renamed"]:
                        base_t = json.loads((LIB / f"{it['tid']}.json").read_text(encoding="utf-8"))
                        p_aug, o_aug = v2mod.make_rename_aug_records(rec, base_t, args.rename_aug, tok, args.max_len)
                        for ra in p_aug:
                            fo.write(json.dumps(ra, ensure_ascii=False) + "\n"); n_pass += 1
                        for ro in o_aug:
                            fv.write(json.dumps(ro, ensure_ascii=False) + "\n"); n_over += 1
                elif tag == "over":
                    fv.write(line); n_over += 1
                else:
                    ff.write(line); n_fail += 1
                fo.flush(); ff.flush(); fv.flush()
                if res["passed"]:
                    _decorate(tpl, plan)
                m = rec["meta"]
                print(f"  -> {tag} tok={res['tokens']} readback_ok={m['readback_ok']} drc_ok={m['drc'].get('ok_effective')} "
                      f"failed_actions={len(m['failed_actions'])} kb={m['kb_queried']} ({time.time()-tv:.0f}s)", flush=True)
            else:
                full_actions = list(plan["places"]) + list(plan["steps"])
                bounds = it["bounds"]
                n_seg = len(bounds)
                buf: list[tuple[str, dict, dict]] = []  # (tag, record, meta)
                last_end_map: dict[str, str] | None = None
                last_ok = False
                for si, (c0, c1) in enumerate(bounds):
                    is_final = si == n_seg - 1
                    chained = (si > 0) and last_ok and last_end_map is not None
                    if not chained:
                        synced = False
                        for _ in range(2):
                            if not v2mod.clean_board(args.sid):
                                continue
                            if c0 == 0 or v2mod.run_unrecorded(args.sid, full_actions[:c0]):
                                synced = True
                                break
                        if not synced:
                            print(f"  [prep-fail] 无法同步到 actions[:{c0}]，跳过剩余段落", flush=True)
                            break
                        cv, rok = v2mod.read_netlist_compact(args.sid)
                        start_map = v2mod._pin_map_from_compact(cv) if rok else {}
                    else:
                        start_map = last_end_map or {}
                    res = record_draw_segment(
                        run_action=run_action, sid=args.sid, tok_len=tok_len, tpl=tpl, plan=plan,
                        actions=full_actions, slice_bounds=(c0, c1), start_map=start_map,
                        seg_idx=si, n_seg=n_seg, is_final=is_final, max_len=args.max_len,
                        style=it["style"], renamed=it["renamed"], vid=vid, kb_prob=args.kb_prob,
                    )
                    rec = res["record"]
                    rec["meta"]["seconds"] = round(time.time() - tv, 1)
                    buf.append((classify(res), rec, res["meta"]))
                    last_ok = bool(res["passed"])
                    last_end_map = res.get("actual_map") or {}
                    print(f"  [seg {si+1}/{n_seg}] range=({c0},{c1}) tok={res['tokens']} passed={res['passed']} "
                          f"touched={rec['meta']['touched_pins']} mism={rec['meta']['mismatch'][:2]}", flush=True)

                # 整变体事务闸：最后一段跑完且整板回读 == 期望，才把本变体全部段落写入正/超长/失败分类
                if not buf:
                    n_prep_fail += 1
                    continue
                reached_end = len(buf) == n_seg
                txn_ok = False
                if reached_end and last_end_map is not None:
                    expected = pin_map_from_nets(plan.get("nets") or {})
                    txn_ok = (last_ok and not _full_mismatch(expected, last_end_map))
                if txn_ok:
                    _decorate(tpl, plan)
                    for tag, rec, m in buf:
                        line = json.dumps(rec, ensure_ascii=False) + "\n"
                        if tag == "pass":
                            fo.write(line); n_pass += 1
                        elif tag == "over":
                            fv.write(line); n_over += 1
                        else:
                            ff.write(line); n_fail += 1
                else:
                    n_txn_fail += 1
                    for tag, rec, m in buf:
                        rec["meta"]["passed"] = False
                        rec["meta"]["quarantine_reason"] = "variant_final_netlist_mismatch"
                        rec["messages"][-1]["content"] = "FINAL: " + jcompact({"netlist_ok": False, "behavior": "generate"})
                        ff.write(json.dumps(rec, ensure_ascii=False) + "\n"); n_fail += 1
                fo.flush(); ff.flush(); fv.flush()
                print(f"  -> segment variant done: txn_ok={txn_ok} segs={len(buf)}/{n_seg} ({time.time()-tv:.0f}s)", flush=True)

            el = time.time() - t0
            prog_p.parent.mkdir(parents=True, exist_ok=True)
            prog_p.write_text(json.dumps({
                "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "work_done": idx + 1, "work_total": len(items), "last_vid": vid, "last_kind": kind,
                "passed_in_train": n_pass, "failed_isolated": n_fail, "overlen_isolated": n_over,
                "prep_fail": n_prep_fail, "txn_fail_variants": n_txn_fail, "elapsed_min": round(el / 60, 1),
            }, ensure_ascii=False, indent=2), encoding="utf-8")

    stat = {"passed_in_train_file": n_pass, "failed_isolated": n_fail, "overlen_isolated": n_over,
            "prep_fail": n_prep_fail, "txn_fail_variants": n_txn_fail, "work_total": len(items),
            "seconds": round(time.time() - t0, 1), "out": str(out_p)}
    (ROOT / "reports" / "draw_traj_stat.json").write_text(json.dumps(stat, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stat, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
