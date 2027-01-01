# -*- coding: utf-8 -*-
"""P0-1 第二段：把第一段（eval_harness_v3_4b.py）产出的模型「需求→网表」答案
拿到真实嘉立创EDA里确定性绘制 + 真实回读 + 官方 DRC，做端到端验收。

流程（每道 generate 题）：
  1. 读 eval/harness_pack_v3/runs/<tag>/<id>.json（第一段答案）；
  2. 题面 BOM 解析 → 按固定网格 place_symbol 放置全部器件；
  3. 按模型网表逐脚 attach_port（引脚外摆同名电源/地端口并画短线，内置回读校验/回滚）；
     失败时换 offset（40/-40/80/-80）重试；
  4. read_schematic_netlist(compact) 真实回读 → 与模型网表的「连通划分」逐一比对；
  5. run_sch_drc → 忽略已知工具链告警（SHOWDANDLING/ONENETNAME）；
     CHECKFLOATPIN 只允许挂在模型没声明要连的脚上（题目允许 n/c 脚悬空）；
  6. e2e_pass = 第一段判卷通过（与 eval/grade_harness_v3.py 完全同参）
                ∧ 绑定合法 ∧ 动作全部成功 ∧ 回读划分一致 ∧ 有效 DRC 通过。

注意：
  * 本脚本会独占 EDA 桌面！运行前必须先停掉采集 worker（relogin_dissect_worker.py）等
    一切其它 EDA 写进程；同一时刻 EDA 桌面只允许一个写进程。
  * 纯离线部分不 import torch/transformers；真机执行时才在 main() 里 import actions.executor。
  * 可断点续跑：报告按题落盘，重跑自动跳过已有记录的题（--force 可重做）。

用法：
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\eval_harness_v3_stage2.py --tag base --sid <session_id>
  ... --only W01,W02   --limit 5   --dry-run（不碰 EDA，只打印计划）   --force   --out PATH
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
EVAL_DIR = ROOT / "eval"
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from grade_harness_semantic import parse_nets, ref_groups, split_pin  # noqa: E402
from grade_harness_v2 import try_align  # noqa: E402

TASKS_DIR = ROOT / "eval/harness_pack_v3/tasks_v3"
TASKS_JSON = ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json"
RUNS_DIR = ROOT / "eval/harness_pack_v3/runs"
REPORT_DIR = ROOT / "reports"

SHEET_W, SHEET_H = 1170, 825          # A4 图框，单位 0.01inch
GRID_COLS, GRID_X0, GRID_Y0 = 5, 110, 120
GRID_DX, GRID_DY = 210, 190
ATTACH_OFFSETS = (40, -40, 80, -80)
# SHOWDANDLING / ONENETNAME：API 建标签/电源符号必带的已知工具链告警。
# ATTRMATCHCODE：系统库里个别器件记录缺供应商属性（如 C15127 AO3401A 的 otherProperty 只有
#   Supplier Footprint 等），单放器件就报 warn——纯属性元数据告警，与电气连接无关（实测 2027-01-01）。
IGNORED_DRC_RULES = ("SHOWDANDLING", "ONENETNAME", "ATTRMATCHCODE")
GND_WORDS = ("GND", "VSS", "VEE", "0V", "GROUND", "EARTH")

_REF_RE = re.compile(r"^[A-Z][A-Z0-9]*$")
_PIN_TOKEN = re.compile(r"[A-Za-z]*\d+")
_NET_BAD = re.compile(r"[^A-Za-z0-9_]+")


# ---------------------------------------------------------------- BOM 解析

def _split_top_level_commas(text: str) -> list[str]:
    out, buf, depth = [], [], 0
    for ch in text:
        if ch in "(（[【":
            depth += 1
        elif ch in ")）]】":
            depth = max(0, depth - 1)
        if ch in ",，" and depth == 0:
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    out.append("".join(buf))
    return out


def _pin_sort_key(pin: str):
    return (0, int(pin), "") if pin.isdigit() else (1, 0, pin)


def parse_pins_from_def(pin_def: str) -> list[str]:
    """把题面「引脚定义」列解析成引脚号列表（大写、去重、自然排序）。

    已覆盖的题面写法：
      1、2（无极性） | 1=阳极(A), 2=阴极(K) | 1、3=电池正极(+), 2、4=电池负极(-)
      A1=VBUS, B1=GND | 1=公共端(COM), 2=掷1(NO), 3=掷2(NC)
    """
    s = str(pin_def or "").strip()
    if not s:
        raise ValueError("empty pin_def")
    pins = []
    for token in _split_top_level_commas(s):
        t = token.strip()
        if not t:
            continue
        head = t.split("=", 1)[0] if "=" in t else re.split(r"[（(]", t, maxsplit=1)[0]
        pins.extend(m.upper() for m in _PIN_TOKEN.findall(head))
    out = sorted(set(pins), key=_pin_sort_key)
    if not out:
        raise ValueError(f"no pins parsed from pin_def: {pin_def!r}")
    return out


def parse_bom_md(md_text: str) -> list[dict]:
    """从题面 markdown 提取器件清单表。解析不到就抛 ValueError（不静默返回空）。"""
    lines = [ln.strip() for ln in str(md_text or "").splitlines()]
    header_i = next((i for i, ln in enumerate(lines)
                     if ln.startswith("|") and "位号" in ln and "LCSC" in ln), None)
    if header_i is None:
        raise ValueError("BOM 表未找到（缺 位号|LCSC 表头）")
    bom, seen = [], set()
    for ln in lines[header_i + 2:]:
        if not ln.startswith("|"):
            break
        cells = [c.strip() for c in ln.strip("|").split("|")]
        if len(cells) != 5:
            continue
        ref, lcsc, value, pin_def, footprint = cells
        if not _REF_RE.match(ref):
            continue
        if not lcsc:
            raise ValueError(f"BOM 行缺 LCSC 编号: {ref}")
        if ref in seen:
            raise ValueError(f"BOM 位号重复: {ref}")
        seen.add(ref)
        bom.append({"ref": ref, "lcsc": lcsc, "value": value, "pin_def": pin_def,
                    "pins": parse_pins_from_def(pin_def), "footprint": footprint})
    if not bom:
        raise ValueError("BOM 表为空")
    return bom


def bom_index(bom: list[dict]) -> dict[str, dict]:
    return {b["ref"].upper(): {"lcsc": b["lcsc"], "pins": set(b["pins"])} for b in bom}


# ---------------------------------------------------------------- 纯计划函数

def plan_places(bom: list[dict], cols: int = GRID_COLS, x0: int = GRID_X0, y0: int = GRID_Y0,
                dx: int = GRID_DX, dy: int = GRID_DY) -> list[dict]:
    out = []
    for i, b in enumerate(bom):
        row, col = divmod(i, cols)
        x, y = x0 + col * dx, y0 + row * dy
        if not (0 <= x <= SHEET_W and 0 <= y <= SHEET_H):
            raise ValueError(f"器件 {b['ref']} 放置坐标 ({x},{y}) 超出 A4 图框")
        out.append({"lcsc": b["lcsc"], "designator": b["ref"], "x": x, "y": y})
    return out


def port_style(net_name: str) -> str:
    u = str(net_name or "").upper()
    return "gnd" if any(w in u for w in GND_WORDS) else "power"


def sanitize_net_name(name: str) -> str:
    s = _NET_BAD.sub("_", str(name or "").strip()).strip("_")
    return (s or "N")[:40]


def plan_port_names(net_names: list[str]) -> dict[str, str]:
    """模型网络名 → 端口名（净化字符 + 去重）。确定性：按传入顺序处理。"""
    out, taken = {}, set()
    for n in net_names:
        base = sanitize_net_name(n)
        cand, k = base, 2
        while cand.upper() in taken:
            cand = f"{base}_{k}"
            k += 1
        taken.add(cand.upper())
        out[n] = cand
    return out


def plan_port_actions(nets: dict[str, set], by_ref: dict) -> list[dict]:
    """每个网络脚一个 attach_port 计划（不含 offset，执行时重试填充）。"""
    live = {n: ps for n, ps in nets.items() if ps}
    names = plan_port_names(sorted(live))
    out = []
    for net in sorted(live):
        style = port_style(net)
        for p in sorted(live[net]):
            ref, pin = split_pin(p)
            out.append({"designator": ref, "pin": pin, "net_name": names[net], "style": style})
    return out


def validate_binding(nets: dict[str, set], by_ref: dict) -> tuple[bool, list[str]]:
    """模型网表的每个脚都必须真实存在于题面 BOM；一个脚不得同时在两个网络里。"""
    errors, owner = [], {}
    for net in sorted(nets):
        pins = nets[net]
        if not pins:
            continue
        for p in sorted(pins):
            ref, pin = split_pin(p)
            if not pin or ref not in by_ref:
                errors.append(f"unknown_ref:{p}")
                continue
            if pin not in by_ref[ref]["pins"]:
                errors.append(f"unknown_pin:{p}")
                continue
            if p in owner and owner[p] != net:
                errors.append(f"pin_in_two_nets:{p}:{owner[p]},{net}")
            else:
                owner[p] = net
    return (not errors), errors


def actual_nets_from_compact(value: dict) -> dict[str, set[str]]:
    out = {}
    nets = value.get("nets") if isinstance(value, dict) else None
    if not isinstance(nets, dict):
        return out
    for net, pins in nets.items():
        if isinstance(pins, str):
            pins = pins.split(",")
        if isinstance(pins, (list, tuple, set)):
            out[str(net)] = {str(p).strip().upper() for p in pins if str(p).strip()}
    return out


def partition_check(model_nets: dict[str, set], actual_nets: dict[str, set]) -> tuple[bool, list[str]]:
    """只比「连通划分」：同网脚必须同网、异网脚必须异网、声明脚不得缺失、不得多出未声明连接。"""
    problems = []
    model_pin_net: dict[str, str] = {}
    for net in sorted(model_nets):
        for p in sorted(model_nets[net]):
            key = str(p).strip().upper()
            if key in model_pin_net and model_pin_net[key] != net:
                problems.append(f"model_pin_in_two_nets:{key}")
            model_pin_net.setdefault(key, net)
    actual_pin_net: dict[str, str] = {}
    for net in sorted(actual_nets):
        for p in sorted(actual_nets[net]):
            key = str(p).strip().upper()
            if key in actual_pin_net and actual_pin_net[key] != net:
                problems.append(f"actual_pin_in_two_nets:{key}")
            actual_pin_net.setdefault(key, net)
    for p in sorted(model_pin_net):
        if p not in actual_pin_net:
            problems.append(f"missing_pin:{p}")
    for p in sorted(actual_pin_net):
        if p not in model_pin_net:
            problems.append(f"extra_pin:{p}")
    net_map: dict[str, set] = {}
    for p, mnet in model_pin_net.items():
        anet = actual_pin_net.get(p)
        if anet is not None:
            net_map.setdefault(mnet, set()).add(anet)
    for mnet in sorted(net_map):
        if len(net_map[mnet]) > 1:
            problems.append(f"split:{mnet}->{sorted(net_map[mnet])}")
    act_map: dict[str, set] = {}
    for mnet, anets in net_map.items():
        for an in anets:
            act_map.setdefault(an, set()).add(mnet)
    for an in sorted(act_map):
        if len(act_map[an]) > 1:
            problems.append(f"merged:{an}<-{sorted(act_map[an])}")
    return (not problems), problems


def drc_summary(drc_value, model_pins: set[str]) -> dict:
    """官方原理图 DRC 结果 → 有效/严格两档结论。

    - SHOWDANDLING / ONENETNAME：已知工具链告警（API 标签/电源标识自带辅助短线、同名重复标签），忽略。
    - CHECKFLOATPIN：挂在「模型没声明要连」的脚上 → 允许（题目允许 n/c 脚悬空）；
                    挂在声明要连的脚上或缺 designator/name → 判错。
    - 其余规则（如短路）一律判错。details 结构异常时保守判错。
    """
    model_pins = {str(p).strip().upper() for p in (model_pins or set())}
    out = {"ok_effective": False, "ok_strict": False, "floating_allowed": [], "floating_errors": [],
           "other_rule_counts": {}, "ignored_rules": {}, "reason": ""}
    if not isinstance(drc_value, dict):
        out["reason"] = "drc_value_not_dict"
        return out
    details = drc_value.get("details")
    if details is None:
        details = []
    if not isinstance(details, list):
        out["reason"] = "drc_details_not_list"
        return out
    allowed, float_err, other, ignored, malformed = [], [], {}, {}, 0
    for d in details:
        if not isinstance(d, dict):
            malformed += 1
            continue
        rule = str(d.get("rule") or "")
        if rule in IGNORED_DRC_RULES:
            ignored[rule] = ignored.get(rule, 0) + 1
            continue
        if rule == "CHECKFLOATPIN":
            prims = d.get("primitives")
            if not isinstance(prims, list) or not prims:
                float_err.append("<unknown-floating>")
                continue
            for pr in prims:
                pr = pr if isinstance(pr, dict) else {}
                des = str(pr.get("designator") or "").strip()
                nm = str(pr.get("name") or "").strip()
                if not des or not nm:
                    float_err.append("<unknown-floating>")
                    continue
                key = f"{des}.{nm}".upper()
                (float_err if key in model_pins else allowed).append(key)
            continue
        other[rule or "<no-rule>"] = other.get(rule or "<no-rule>", 0) + 1
    if malformed:
        other["<malformed>"] = malformed
    out["floating_allowed"] = sorted(set(allowed))
    out["floating_errors"] = sorted(set(float_err))
    out["other_rule_counts"] = other
    out["ignored_rules"] = ignored
    out["ok_effective"] = not float_err and not other
    out["ok_strict"] = out["ok_effective"] and not allowed
    if not out["ok_effective"]:
        out["reason"] = "drc_effective_errors"
    return out


# ---------------------------------------------------------------- 统计

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """二项比例的 Wilson 95% 置信区间；n=0 返回 (0, 1)。"""
    k, n = max(0, int(k)), int(n)
    if n <= 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    margin = z * math.sqrt(max(0.0, p * (1 - p) / n + z * z / (4 * n * n))) / denom
    return (round(max(0.0, center - margin), 6), round(min(1.0, center + margin), 6))


def layer_label(task: dict) -> str:
    ly = task.get("layer")
    return "edge" if ly in (0, "0", None, "") else str(ly)


def _rate_block(recs: list[dict]) -> dict:
    scored = [r for r in recs if r.get("has_submission") and r.get("e2e_pass") is not None]
    n = len(scored)
    e2e = sum(1 for r in scored if r.get("e2e_pass"))
    s1 = [r for r in scored if r.get("stage1_rubric_ok") is not None]
    s1k = sum(1 for r in s1 if r.get("stage1_rubric_ok"))
    rl = [r for r in scored if r.get("realize_ok") is not None]
    rlk = sum(1 for r in rl if r.get("realize_ok"))
    lo, hi = wilson(e2e, n)
    return {"n": n, "e2e_pass": e2e, "e2e_rate": round(e2e / n, 4) if n else 0.0,
            "e2e_wilson": [lo, hi],
            "stage1_pass": s1k, "stage1_n": len(s1),
            "stage1_rate": round(s1k / len(s1), 4) if s1 else 0.0,
            "realize_ok": rlk, "realize_n": len(rl),
            "realize_rate": round(rlk / len(rl), 4) if rl else 0.0}


def summarize(records: dict[str, dict], meta_by_id: dict[str, dict]) -> dict:
    ids = list(meta_by_id)
    recs = [records[i] for i in ids if i in records]
    missing = sorted(i for i in ids if i in records and not records[i].get("has_submission"))
    not_run = sorted(i for i in ids if i not in records)
    by_layer: dict[str, list] = {}
    by_level: dict[str, list] = {}
    for i in ids:
        r = records.get(i)
        if r is None:
            continue
        t = meta_by_id[i]
        by_layer.setdefault(layer_label(t), []).append(r)
        by_level.setdefault(str(t.get("level") or "?"), []).append(r)
    return {"n_tasks": len(ids), "n_recorded": len(recs),
            "n_with_submission": sum(1 for r in recs if r.get("has_submission")),
            "n_missing_submission": len(missing), "missing_ids": missing,
            "not_run_ids": not_run,
            "overall": _rate_block(recs),
            "by_layer": {k: _rate_block(v) for k, v in sorted(by_layer.items())},
            "by_level": {k: _rate_block(v) for k, v in sorted(by_level.items())}}


# ---------------------------------------------------------------- 编排

def _err_of(res) -> dict:
    e = (res or {}).get("error")
    if isinstance(e, dict):
        return {"code": str(e.get("code") or ""), "message": str(e.get("message") or "")[:200]}
    return {"code": "UNKNOWN", "message": str(e)[:200]}


def _safe_call(run_action, action: str, args: dict) -> dict:
    try:
        r = run_action(action, args)
    except Exception as ex:  # 执行器异常不中断整轮评测，落成失败动作
        return {"ok": False, "value": None,
                "error": {"code": "EXCEPTION", "message": f"{type(ex).__name__}: {str(ex)[:200]}"}}
    if not isinstance(r, dict):
        return {"ok": False, "value": None, "error": {"code": "BAD_RESULT", "message": str(r)[:200]}}
    return r


def realize_task(task: dict, submission: dict | None, md_text: str | None, run_action, clear_board,
                 offsets=ATTACH_OFFSETS) -> dict:
    """在真机（或注入的 mock）上实现一道题并给出端到端判定。"""
    t0 = time.time()
    tid = str(task.get("id") or (submission or {}).get("id") or "?")
    exp = str(task.get("expect_behavior") or "generate")
    rec = {"id": tid, "level": task.get("level"), "layer": layer_label(task), "expect_behavior": exp,
           "has_submission": submission is not None,
           "submission_behavior": str((submission or {}).get("behavior") or "").strip().lower(),
           "behavior_match": None, "parse_failed": bool((submission or {}).get("_parseFailed")),
           "stage1_rubric_ok": None, "stage1_why": "",
           "binding_ok": None, "binding_errors": [],
           "exec_ok": None, "failed_actions": [],
           "readback": None, "readback_ok": None, "readback_errors": [],
           "drc": None, "realize_ok": None, "e2e_pass": False, "e2e_why": []}

    def _done():
        rec["elapsedSec"] = round(time.time() - t0, 2)
        return rec

    if submission is None:
        rec["e2e_why"] = ["no_submission"]
        return _done()
    beh = rec["submission_behavior"]
    if exp in ("refuse", "ask"):
        rec["behavior_match"] = (beh == exp)
        rec["e2e_pass"] = rec["behavior_match"]
        rec["e2e_why"] = [] if rec["e2e_pass"] else [f"behavior:{beh or '?'}!={exp}"]
        return _done()

    rec["behavior_match"] = (beh == "generate")
    why = [] if rec["behavior_match"] else [f"behavior:{beh or '?'}!=generate"]
    raw_nets = submission.get("netlist")
    pred = parse_nets(raw_nets) if isinstance(raw_nets, dict) else {}
    try:
        rub_ok, rub_why = try_align(pred, ref_groups(task.get("assertions") or {}))
    except Exception as ex:  # 判卷器异常：记失败原因，不让整轮崩
        rub_ok, rub_why = False, f"grader_error:{type(ex).__name__}:{str(ex)[:80]}"
    rec["stage1_rubric_ok"] = bool(rub_ok)
    rec["stage1_why"] = str(rub_why)
    if not rub_ok:
        why.append("rubric_fail")
    if rec["parse_failed"]:
        rec["e2e_why"] = why + ["parse_failed"]
        return _done()
    live = {n: ps for n, ps in pred.items() if ps}
    if not live:
        rec["e2e_why"] = why + ["empty_netlist"]
        return _done()
    try:
        bom = parse_bom_md(md_text or "")
    except ValueError as ex:
        rec["binding_ok"] = False
        rec["binding_errors"] = [f"bom_parse_error:{ex}"]
        rec["realize_ok"] = False
        rec["e2e_why"] = why + ["bom_parse_error"]
        return _done()
    by_ref = bom_index(bom)
    ok_bind, bind_errs = validate_binding(pred, by_ref)
    rec["binding_ok"] = ok_bind
    rec["binding_errors"] = bind_errs[:20]
    if not ok_bind:
        rec["realize_ok"] = False
        rec["e2e_why"] = why + ["binding_invalid"]
        return _done()
    if not rec["behavior_match"]:
        rec["realize_ok"] = False
        rec["e2e_why"] = why
        return _done()

    try:
        cleared = bool(clear_board())
    except Exception:
        cleared = False
    if not cleared:
        rec["exec_ok"] = False
        rec["realize_ok"] = False
        rec["e2e_why"] = why + ["clear_board_failed"]
        return _done()

    failed = []
    for pl in plan_places(bom):
        r = _safe_call(run_action, "place_symbol", pl)
        if not r.get("ok"):
            failed.append({"action": "place_symbol", "args": pl, "error": _err_of(r)})
            break
    if failed:
        rec["exec_ok"] = False
        rec["failed_actions"] = failed[:30]
        rec["realize_ok"] = False
        rec["e2e_why"] = why + ["place_failed"]
        return _done()

    for port in plan_port_actions(pred, by_ref):
        ok, last = False, None
        for off in offsets:
            args2 = dict(port)
            args2["offset"] = off
            r = _safe_call(run_action, "attach_port", args2)
            if r.get("ok"):
                ok = True
                break
            last = _err_of(r)
        if not ok:
            failed.append({"action": "attach_port", "pin": f"{port['designator']}.{port['pin']}",
                           "args": port, "error": last or {}})
    rec["failed_actions"] = failed[:30]
    rec["exec_ok"] = not failed

    r_nl = _safe_call(run_action, "read_schematic_netlist", {"compact": True})
    if r_nl.get("ok") and isinstance(r_nl.get("value"), dict):
        val = r_nl["value"]
        actual = actual_nets_from_compact(val)
        rec["readback"] = {"netCount": val.get("netCount"), "pinTotal": val.get("pinTotal"),
                           "connectedPinCount": val.get("connectedPinCount"), "nets": len(actual)}
        rb_ok, rb_errs = partition_check(pred, actual)
        rec["readback_ok"] = rb_ok
        rec["readback_errors"] = rb_errs[:20]
    else:
        rec["readback_ok"] = False
        rec["readback_errors"] = ["readback_call_failed:" + _err_of(r_nl).get("code", "")]

    r_drc = _safe_call(run_action, "run_sch_drc", {})
    model_pins = {p for ps in pred.values() for p in ps}
    if r_drc.get("ok") and isinstance(r_drc.get("value"), dict):
        drc = drc_summary(r_drc["value"], model_pins)
    else:
        drc = {"ok_effective": False, "ok_strict": False, "floating_allowed": [], "floating_errors": [],
               "other_rule_counts": {}, "ignored_rules": {},
               "reason": "drc_call_failed:" + _err_of(r_drc).get("code", "")}
    rec["drc"] = drc
    rec["realize_ok"] = bool(rec["exec_ok"] and rec["readback_ok"] and drc.get("ok_effective"))
    if not rec["exec_ok"]:
        why.append("exec_failed")
    if not rec["readback_ok"]:
        why.append("readback_mismatch")
    if not drc.get("ok_effective"):
        why.append("drc_" + str(drc.get("reason") or "error"))
    rec["e2e_pass"] = bool(rec["behavior_match"] and rub_ok and rec["realize_ok"])
    rec["e2e_why"] = [] if rec["e2e_pass"] else why
    return _done()


# ---------------------------------------------------------------- 真机接线（main 才用）

def bind_runner(sid: str):
    from actions import executor

    def run_action(action: str, arguments: dict) -> dict:
        try:
            return executor.execute_action(action, arguments, sid)
        except Exception as ex:
            return {"ok": False, "value": None,
                    "error": {"code": "EXCEPTION", "message": f"{type(ex).__name__}: {str(ex)[:200]}"}}
    return run_action


def make_clear_board(sid: str, run_action) -> callable:
    from eval.runner import _clear_board

    def clear_board() -> bool:
        for _ in range(4):
            run_action("open_schematic", {})
            try:
                _clear_board(sid)
            except Exception:
                pass
            comps = run_action("get_schematic_components", {})
            wires = run_action("get_schematic_wires", {})
            nl = run_action("read_schematic_netlist", {"compact": True})
            c_ok = comps.get("ok") and isinstance(comps.get("value"), dict)
            w_ok = wires.get("ok") and isinstance(wires.get("value"), dict)
            n_ok = nl.get("ok") and isinstance(nl.get("value"), dict)
            if c_ok and w_ok and n_ok:
                if (comps["value"].get("count", 99) <= 1 and wires["value"].get("count", 99) == 0
                        and not nl["value"].get("connectedPinCount")):
                    return True
        return False
    return clear_board


# ---------------------------------------------------------------- 报告与 CLI

def dumps_report(obj: dict) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def load_tasks() -> tuple[list[dict], dict[str, dict]]:
    tasks = json.loads(TASKS_JSON.read_text(encoding="utf-8"))["tasks"]
    return tasks, {t["id"]: t for t in tasks}


def load_submission(runs_dir: Path, tid: str) -> dict | None:
    p = runs_dir / f"{tid}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"id": tid, "behavior": "", "netlist": {}, "_parseFailed": True}


def select_ids(tasks: list[dict], only: str | None, limit: int | None) -> list[str]:
    ids = [t["id"] for t in tasks]
    if only:
        keys = [k.strip() for k in only.split(",") if k.strip()]
        ids = [i for i in ids if any(i == k or i.startswith(k) for k in keys)]
    if limit is not None:
        ids = ids[:int(limit)]
    return ids


def print_summary(summary: dict) -> None:
    o = summary["overall"]
    print(f"\n== 端到端总览（已评 {o['n']} 题，缺提交 {summary['n_missing_submission']} 题，"
          f"未跑 {len(summary['not_run_ids'])} 题）==")
    print(f"  总分 e2e: {o['e2e_pass']}/{o['n']} = {o['e2e_rate'] * 100:.1f}%  "
          f"Wilson95%=[{o['e2e_wilson'][0]:.3f}, {o['e2e_wilson'][1]:.3f}]")
    print(f"  第一段网表判卷: {o['stage1_pass']}/{o['stage1_n']} = {o['stage1_rate'] * 100:.1f}%   "
          f"真机可画且回读一致: {o['realize_ok']}/{o['realize_n']} = {o['realize_rate'] * 100:.1f}%")
    for label, key in (("按层数", "by_layer"), ("按难度", "by_level")):
        parts = []
        for k, b in summary[key].items():
            parts.append(f"{k}: {b['e2e_pass']}/{b['n']} ({b['e2e_rate'] * 100:.0f}%)")
        print(f"  {label}: " + "; ".join(parts))


def dry_run(tasks: list[dict], by_id: dict, runs_dir: Path, ids: list[str]) -> None:
    for tid in ids:
        t = by_id[tid]
        sub = load_submission(runs_dir, tid)
        if sub is None:
            print(f"[dry] {tid}  缺提交")
            continue
        exp = t.get("expect_behavior") or "generate"
        beh = str(sub.get("behavior") or "").strip().lower()
        if exp in ("refuse", "ask"):
            print(f"[dry] {tid}  expect={exp} behavior={beh} -> {'PASS' if beh == exp else 'FAIL'}")
            continue
        md = (TASKS_DIR / f"{tid}.md").read_text(encoding="utf-8")
        bom = parse_bom_md(md)
        by_ref = bom_index(bom)
        pred = parse_nets(sub.get("netlist")) if isinstance(sub.get("netlist"), dict) else {}
        live = {k: v for k, v in pred.items() if v}
        if not live:
            print(f"[dry] {tid}  parseFailed={bool(sub.get('_parseFailed'))} empty_netlist -> FAIL")
            continue
        ok_b, errs = validate_binding(pred, by_ref)
        rub, rub_why = try_align(pred, ref_groups(t.get("assertions") or {}))
        n_ports = len(plan_port_actions(pred, by_ref)) if ok_b else 0
        print(f"[dry] {tid}  rubric={'PASS' if rub else 'FAIL'} binding={'OK' if ok_b else 'BAD'} "
              f"places={len(bom)} ports={n_ports}"
              + (f"  bind_errs={errs[:3]}" if not ok_b else "")
              + ("" if rub else f"  ({rub_why[:60]})"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="harness_pack_v3 第二段：真机绘制 + 回读 + DRC 验收")
    ap.add_argument("--tag", required=True, help="第一段模型标签，如 base / mix_v2 / mix_v3")
    ap.add_argument("--sid", default=None, help="EDA 会话 id（真机执行必填）")
    ap.add_argument("--only", default=None, help="只跑这些题（id 或前缀，逗号分隔）")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=None, help="报告路径（默认 reports/eval_harness_v3_stage2_<tag>.json）")
    ap.add_argument("--force", action="store_true", help="忽略已有报告，全部重跑")
    ap.add_argument("--dry-run", action="store_true", help="不碰 EDA，只打印每题的绘制计划")
    args = ap.parse_args()

    tasks, by_id = load_tasks()
    runs_dir = RUNS_DIR / args.tag
    out_path = Path(args.out) if args.out else REPORT_DIR / f"eval_harness_v3_stage2_{args.tag}.json"
    ids = select_ids(tasks, args.only, args.limit)

    if args.dry_run:
        dry_run(tasks, by_id, runs_dir, ids)
        return 0
    if not args.sid:
        print("必须传 --sid（真机绘制需要已激活的 EDA 会话）；只看计划请加 --dry-run")
        return 2

    print("⚠ 本脚本独占 EDA 桌面：请确认已停掉采集 worker 等其它 EDA 写进程。")
    report = {"tag": args.tag, "sid": args.sid, "version": 1,
              "harness": "eval_harness_v3_stage2",
              "startedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "updatedAt": "",
              "tasks": {}, "summary": {}}
    if out_path.exists() and not args.force:
        try:
            old = json.loads(out_path.read_text(encoding="utf-8"))
            if old.get("tag") == args.tag and isinstance(old.get("tasks"), dict):
                report["tasks"] = old["tasks"]
                report["startedAt"] = old.get("startedAt") or report["startedAt"]
            elif old.get("tag") != args.tag:
                print(f"报告 {out_path} 的 tag={old.get('tag')} 与 --tag {args.tag} 不一致；换 --out 或加 --force")
                return 2
        except Exception as ex:
            print(f"旧报告无法解析（{ex}），将重新生成")

    run_action = bind_runner(args.sid)
    clear_board = make_clear_board(args.sid, run_action)
    todo = [i for i in ids if args.force or i not in report["tasks"]]
    print(f"[stage2:{args.tag}] 共 {len(ids)} 题，待跑 {len(todo)} 题（已有 {len(ids) - len(todo)} 题）")

    for n, tid in enumerate(todo, 1):
        t = by_id[tid]
        sub = load_submission(runs_dir, tid)
        md = None
        if (t.get("expect_behavior") or "generate") == "generate":
            md = (TASKS_DIR / f"{tid}.md").read_text(encoding="utf-8")
        rec = realize_task(t, sub, md, run_action, clear_board)
        report["tasks"][tid] = rec
        report["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
        report["summary"] = summarize(report["tasks"], by_id)
        _atomic_write(out_path, dumps_report(report))
        drc_txt = "-"
        if rec.get("drc"):
            d = rec["drc"]
            drc_txt = ("eff_ok" if d.get("ok_effective") else "eff_FAIL")
        print(f"[stage2:{args.tag}] {n}/{len(todo)} {tid} e2e={'PASS' if rec['e2e_pass'] else 'FAIL'} "
              f"rubric={rec.get('stage1_rubric_ok')} realize={rec.get('realize_ok')} drc={drc_txt} "
              f"why={','.join(rec.get('e2e_why') or []) or '-'} t={rec.get('elapsedSec')}s", flush=True)

    report["summary"] = summarize(report["tasks"], by_id)
    report["updatedAt"] = time.strftime("%Y-%m-%d %H:%M:%S")
    _atomic_write(out_path, dumps_report(report))
    print_summary(report["summary"])
    print(f"\n报告已写入 {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
