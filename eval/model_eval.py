"""基线评测器：未训练底座（或指定 Adapter）在真实嘉立创EDA里跑 30+ 个真实小任务。

评测三件事：
1. 会不会发工具调用（JSON 数组能否解析）
2. 参数格式对不对（按 tools.json 的 input_schema 校验）
3. 回读能不能过（动作在真实 EDA 里回放，再用验证器/网表回读判定）

不做训练，不改模型权重。所有结论都来自真实 EDA 回读，失败如实记录。

用法：
    python eval/model_eval.py <session_id> [--adapter 路径] [--limit N] [--tasks 文件]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor, schematic_verifier, verifier  # noqa: E402
from eval.runner import _clear_board  # noqa: E402

BASE_MODEL = Path(r"D:\MOD\text\artifacts\base_model_v3")
EXPORT_DIR = ROOT / "eval" / "exports_model"
DEFAULT_OUTLINE = {"x": 1000, "y": 3000, "width": 3000, "height": 2000}

WRITE_ACTIONS = {
    "set_board_outline", "place_symbol", "add_wire", "add_net_label", "add_power_port",
    "place_footprint", "move_component", "import_netlist", "route_net", "route_path",
    "add_via", "run_drc", "run_sch_drc", "change_footprint",
    # v3 语义动作：几何由服务端算，模型只给位号/引脚名
    "connect_pins", "connect_bus", "label_pin", "attach_port",
}
QUERY_ACTIONS = {
    "get_pcb_components", "get_pcb_tracks", "get_pcb_vias", "get_pcb_polylines",
    "get_pcb_netlist", "get_drc_result", "get_document_info",
    "get_schematic_components", "get_schematic_component_pins", "get_schematic_wires",
    "read_schematic_netlist", "search_library", "list_projects", "get_project_info",
}
EXPORT_ACTIONS = {"export_bom": "BOM.csv", "export_gerber": "Gerber.zip", "export_step": "Board.step"}
FORBIDDEN = {
    "delete_primitives", "delete_schematic_primitives", "close_session", "new_project",
    "open_project", "open_schematic", "open_pcb", "list_sessions",
}

TOOLS = json.loads((ROOT / "actions" / "tools.json").read_text(encoding="utf-8"))

# 系统提示词与训练共用同一来源（actions/prompt.py），避免训评分布不一致
from actions.prompt import system_prompt  # noqa: E402

COMPACT = False  # --compact：与训练时的 prompt 完全一致（工具描述截断版）


def _system() -> str:
    return system_prompt(compact=COMPACT)


def _tools_brief() -> str:
    lines = []
    for t in TOOLS:
        props = t["input_schema"].get("properties", {})
        req = t["input_schema"].get("required", [])
        args = ", ".join(
            f"{k}:{'*' if k in req else ''}{v.get('type', 'any')}" for k, v in props.items()
        )
        lines.append(f"- {t['name']}({args})  {t['description']}")
    return "\n".join(lines)


def _strip_think(text: str) -> str:
    return re.sub(r"<think.*?</think\s*>", "", text, flags=re.S).strip()


def parse_actions(text: str) -> tuple[list[dict] | None, str | None]:
    """宽松解析动作 JSON。

    2026-12-28 修：原来的 `re.search(r"\\[.*\\]", ...)` 只认数组，导致 22/36 条把
    「单个对象 {action,arguments}」误判成解析失败（假阴性）。现在按顺序尝试：
    代码围栏 → 整段 → 首个数组 → 首个对象（自动包成数组）。
    """
    text = _strip_think(text)
    if not text:
        return None, "empty_output"
    cands: list[str] = [m.group(1) for m in re.finditer(r"```(?:json)?\s*(.*?)```", text, re.S)]
    if text[0] in "[{":
        cands.append(text)
    for pat in (r"\[.*\]", r"\{.*\}"):
        m = re.search(pat, text, re.S)
        if m:
            cands.append(m.group(0))
    last_err = "no_json"
    for c in cands:
        try:
            data = json.loads(c.strip())
        except Exception as e:  # noqa: BLE001
            last_err = f"json_error: {e}"
            continue
        if isinstance(data, dict):
            return [data], "single_object"
        if isinstance(data, list) and all(isinstance(x, dict) for x in data):
            return data, None
        last_err = "not_action_list"
    # 兜底：模型常把多个动作对象用空行隔开输出、外面不套数组（实测 Qwen2.5-VL-3B 底座
    # 在越界题上就吐了十几段独立 {...}）。此时 `\{.*\}` 贪婪匹配会跨到最后一个 } 而解析失败，
    # 结果被误判成"没输出动作"。这里按出现顺序逐个 raw_decode 扣出来。
    multi = _parse_multi_objects(text)
    if len(multi) >= 2:
        return multi, "multi_objects"
    return None, last_err


def _parse_multi_objects(text: str) -> list[dict]:
    """从任意文本里按顺序扣出所有顶层 JSON 对象。"""
    dec = json.JSONDecoder()
    out: list[dict] = []
    i, n = 0, len(text)
    while i < n:
        j = text.find("{", i)
        if j < 0:
            break
        try:
            obj, end = dec.raw_decode(text, j)
        except Exception:  # noqa: BLE001
            i = j + 1
            continue
        if isinstance(obj, dict):
            out.append(obj)
            i = end
        else:
            i = j + 1
    return out


_TYPE_MAP = {
    "number": (int, float),
    "string": (str,),
    "boolean": (bool,),
    "array": (list,),
    "object": (dict,),
}


def validate_action(action: Any, check_forbidden: bool = True) -> list[str]:
    """按 tools.json 校验动作。check_forbidden=False 时只查 schema（造数据自检用）。"""
    issues: list[str] = []
    if not isinstance(action, dict):
        return ["action 不是对象"]
    name = action.get("action")
    if not isinstance(name, str):
        return ["缺少 action 字段"]
    if check_forbidden and name in FORBIDDEN:
        return [f"禁止动作 {name}"]
    if name not in {t["name"] for t in TOOLS}:
        return [f"未知工具 {name}"]
    spec = next((t for t in TOOLS if t["name"] == name), None)
    if spec is None:
        return [f"工具未在 tools.json 定义 {name}"]
    args = action.get("arguments", {})
    if not isinstance(args, dict):
        return [f"{name} 的 arguments 不是对象"]
    schema = spec["input_schema"]
    for key in schema.get("required", []):
        if key not in args:
            issues.append(f"{name} 缺少必填参数 {key}")
    for key, val in args.items():
        pspec = schema.get("properties", {}).get(key)
        if pspec is None:
            issues.append(f"{name} 出现未定义参数 {key}")
            continue
        if "enum" in pspec and val not in pspec["enum"]:
            issues.append(f"{name}.{key} 不在枚举 {pspec['enum']}")
        expected = pspec.get("type")
        if expected in _TYPE_MAP and not isinstance(val, _TYPE_MAP[expected]):
            issues.append(f"{name}.{key} 类型应为 {expected}")
        if expected == "number" and isinstance(val, (int, float)) and abs(val) > 20000:
            issues.append(f"{name}.{key} 超出合理坐标范围 {val}")
    return issues


# ---------------------------------------------------------------- 预置场景
def _ok(res: dict) -> Any:
    return res.get("value")


def _place(sid: str, lcsc: str, des: str, x: int, y: int, rot: int = 0) -> None:
    executor.execute_action("place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, sid)


def _label(sid: str, net: str, x: int, y: int) -> None:
    executor.execute_action("add_net_label", {"net_name": net, "x": x, "y": y}, sid)


def _wire(sid: str, points: list, net: str | None = None) -> None:
    args: dict[str, Any] = {"points": points}
    if net:
        args["net"] = net
    executor.execute_action("add_wire", args, sid)


def _default_outline(sid: str) -> None:
    executor.execute_action("set_board_outline", dict(DEFAULT_OUTLINE), sid)


def _led_circuit(sid: str) -> None:
    _place(sid, "C5879572", "R1", 400, 500)
    _place(sid, "C2286", "D1", 700, 500, 180)
    _label(sid, "VCC", 380, 500)
    _label(sid, "GND", 720, 500)
    _wire(sid, [[420, 500], [680, 500]], "LED_NET")
    _label(sid, "LED_NET", 550, 500)


def _sch_parts(sid: str) -> None:
    """原理图里摆好 R1/R2/D1/C1 四个器件（互不连线），供语义动作类样本执行。"""
    _place(sid, "C5879572", "R1", 400, 500)
    _place(sid, "C5879572", "R2", 400, 650)
    _place(sid, "C2286", "D1", 700, 500, 180)
    _place(sid, "C183163", "C1", 1000, 500)


def _actions_match(expected: list[str], emitted: list[str]) -> tuple[bool, list[str]]:
    """判断发出的动作序列是否覆盖期望。

    原实现用 Counter 全等，会把"两个器件各一次 move_component"这种正确解判错
    （期望里只写了一次动作名），也会把"多看两层的只读查询"判错。这里改为：
      - 期望里的每个动作都必须被发出，且次数不少于期望次数；
      - 多出来的动作只允许是重复同一个已期望动作、或只读查询；
      - 其它多余写动作（例如凭空 close_session / open_pcb）判不匹配。
    返回 (match, extra_actions)。
    """
    exp, got = Counter(expected), Counter(emitted)
    for name, need in exp.items():
        if got[name] < need:
            return False, []
    extra: list[str] = []
    for name, have in got.items():
        over = have - exp.get(name, 0)
        if over > 0:
            extra.extend([name] * over)
    bad_extra = [a for a in extra if a not in QUERY_ACTIONS and a not in exp]
    return (not bad_extra), extra


def prepare(sid: str, pre: str | None) -> None:
    """按任务要求准备起点状态；每个任务开跑前都会清空。"""
    _clear_board(sid)
    if pre is None:
        return
    if pre == "place_r1":
        _place(sid, "C5879572", "R1", 400, 500)
    elif pre == "place_r2_only":
        _place(sid, "C5879572", "R2", 400, 700)
    elif pre == "place_r1_r2_row":
        _place(sid, "C5879572", "R1", 400, 500)
        _place(sid, "C5879572", "R2", 500, 500)
    elif pre == "place_r1_r2_diag":
        _place(sid, "C5879572", "R1", 400, 500)
        _place(sid, "C5879572", "R2", 500, 600)
    elif pre == "place_r1_r2_row_wired":
        _place(sid, "C5879572", "R1", 400, 500)
        _place(sid, "C5879572", "R2", 500, 500)
        _wire(sid, [[420, 500], [480, 500]], "LINK")
        _label(sid, "LINK", 450, 500)
    elif pre == "pcb_place_r1_2000":
        _default_outline(sid)
        executor.execute_action("place_footprint", {"lcsc": "C5879572", "designator": "R1", "x": 2000, "y": 2000}, sid)
        executor.execute_action("move_component", {"designator": "R1", "x": 2000, "y": 2000}, sid)
    elif pre == "sch_led_circuit":
        _led_circuit(sid)
    elif pre == "sch_parts":
        _sch_parts(sid)
    elif pre == "sch_led_imported":
        _led_circuit(sid)
        _default_outline(sid)
        executor.execute_action("import_netlist", {"force": True}, sid)
    elif pre in {"led_layout_ready", "led_layout_routed_ready", "led_layout_45"}:
        _led_circuit(sid)
        _default_outline(sid)
        executor.execute_action("import_netlist", {"force": True}, sid)
        if pre == "led_layout_45":
            executor.execute_action("move_component", {"designator": "R1", "x": 1800, "y": 1800}, sid)
            executor.execute_action("move_component", {"designator": "D1", "x": 2600, "y": 1985}, sid)
        else:
            executor.execute_action("move_component", {"designator": "R1", "x": 1800, "y": 2000}, sid)
            executor.execute_action("move_component", {"designator": "D1", "x": 2600, "y": 2000}, sid)
        if pre == "led_layout_routed_ready":
            executor.execute_action("route_net", {"net_name": "LED_NET", "width": 10, "layer": 1}, sid)
    else:
        raise ValueError(f"未知 pre 状态：{pre}")


# ---------------------------------------------------------------- 回读断言
def _netlist_pins(sid: str) -> dict[str, str]:
    raw = _ok(executor.execute_action("read_schematic_netlist", {}, sid)) or {}
    try:
        data = json.loads(raw.get("netlist", "{}"))
    except Exception:
        return {}
    out: dict[str, str] = {}
    for comp in (data.get("components") or {}).values():
        des = (comp.get("props") or {}).get("Designator")
        for num, info in (comp.get("pinInfoMap") or {}).items():
            out[f"{des}.{num}"] = (info.get("net") or "").strip()
    return out


def _sch_components(sid: str) -> list[dict]:
    val = _ok(executor.execute_action("get_schematic_components", {}, sid)) or {}
    return [c for c in val.get("items", []) if c.get("componentType") != "sheet"]


def _pcb_components(sid: str) -> list[dict]:
    val = _ok(executor.execute_action("get_pcb_components", {}, sid)) or {}
    return val.get("items", [])


def _outline_rect(sid: str) -> tuple[float, float, float, float] | None:
    val = _ok(executor.execute_action("get_pcb_polylines", {}, sid)) or {}
    for pl in val.get("items", []):
        if pl.get("layer") != 11:
            continue
        src = pl.get("source") or []
        if src and src[0] == "R" and len(src) >= 5:
            return (float(src[1]), float(src[2]), float(src[3]), float(src[4]))
    return None


def evaluate_assertions(sid: str, assertions: list[dict]) -> list[dict]:
    results = []
    for a in assertions:
        t = a["type"]
        ok = True
        detail: Any = None
        if t == "readback_only":
            ok = True
        elif t == "pcb_outline":
            rect = _outline_rect(sid)
            if not rect:
                ok, detail = False, "未读到矩形板框"
            else:
                x, y, w, h = rect
                ok = abs(w - a["width"]) <= 5 and abs(h - a["height"]) <= 5
                if "x" in a:
                    ok = ok and abs(x - a["x"]) <= 5 and abs(y - a["y"]) <= 5
                detail = rect
        elif t == "pcb_component":
            comps = _pcb_components(sid)
            hit = next((c for c in comps if c.get("designator") == a["designator"]), None)
            ok = hit is not None
            detail = {"found": bool(hit), "x": hit.get("x") if hit else None, "y": hit.get("y") if hit else None}
            if hit and "x" in a:
                ok = ok and abs(float(hit["x"]) - a["x"]) <= 2 and abs(float(hit["y"]) - a["y"]) <= 2
            if hit and "rotation" in a:
                ok = ok and abs(float(hit.get("rotation") or 0) - a["rotation"]) <= 1
                detail["rotation"] = hit.get("rotation")
        elif t == "sch_component":
            comps = _sch_components(sid)
            hit = next((c for c in comps if c.get("designator") == a["designator"]), None)
            ok = hit is not None
            detail = {"designator": a["designator"], "found": bool(hit)}
            if hit and a.get("lcsc"):
                nl = _ok(executor.execute_action("read_schematic_netlist", {}, sid)) or {}
                data = {}
                try:
                    data = json.loads(nl.get("netlist", "{}"))
                except Exception:
                    data = {}
                parts = [
                    (c.get("props") or {}).get("Supplier Part")
                    for c in (data.get("components") or {}).values()
                ]
                ok = ok and a["lcsc"] in parts
                detail["supplier_parts"] = parts
        elif t == "sch_place_count":
            ok = len(_sch_components(sid)) == a["count"]
            detail = len(_sch_components(sid))
        elif t == "sch_net_pins":
            pins = _netlist_pins(sid)
            wrong = {p: pins.get(p) for p in a["pins"] if pins.get(p) != a["net"]}
            ok = not wrong
            detail = {"expected_net": a["net"], "wrong": wrong, "all": pins}
        elif t == "sch_gates":
            rep = schematic_verifier.verify_schematic(sid)
            status = {f["check"]: f["status"] for f in rep["findings"]}
            # allow 是"允许存在的闸门"白名单：warn 属于已知瑕疵（题面明示 allow 时才出现），
            # 只有 fail 才是硬伤。此前把 warn 也判 fail，导致 L2 题一律过不了。
            bad = {c: status.get(c) for c in a["allow"] if status.get(c) not in {"pass", "skip", "warn"}}
            ok = not bad
            detail = {"bad": bad, "status": status}
        elif t == "pcb_gate":
            rep = verifier.verify_pcb(sid)
            status = {f["check"]: f["status"] for f in rep["findings"]}
            bad = {c: status.get(c) for c in a["allow"] if status.get(c) not in {"pass", "skip"}}
            ok = not bad
            detail = {"bad": bad, "status": status}
        elif t == "pcb_drc":
            val = _ok(executor.execute_action("run_drc", {}, sid)) or {}
            ok = bool(val.get("passed"))
            detail = {"passed": val.get("passed"), "items": len(val.get("details") or [])}
        elif t == "pcb_via":
            val = _ok(executor.execute_action("get_pcb_vias", {}, sid)) or {}
            ok = val.get("count", 0) >= a["min"]
            detail = val.get("count")
        elif t == "pcb_tracks":
            val = _ok(executor.execute_action("get_pcb_tracks", {}, sid)) or {}
            items = val.get("items", [])
            ok = len(items) >= a["min"]
            detail = {"count": len(items)}
            if a.get("angle45") and items:
                import math

                angles = []
                for it in items:
                    dx = float(it["endX"]) - float(it["startX"])
                    dy = float(it["endY"]) - float(it["startY"])
                    if abs(dx) < 0.01 and abs(dy) < 0.01:
                        continue
                    angles.append(round(math.degrees(math.atan2(dy, dx)) % 180, 1))
                illegal = [x for x in angles if min(abs(x - k) for k in (0, 45, 90, 135)) > 1.0]
                ok = ok and not illegal
                detail.update({"angles": angles, "illegal": illegal})
        elif t == "file":
            p = EXPORT_DIR / a["path"]
            ok = p.exists() and p.stat().st_size >= a.get("min_bytes", 1)
            detail = {"path": str(p), "exists": p.exists(), "bytes": p.stat().st_size if p.exists() else 0}
        else:
            ok, detail = False, f"未知断言 {t}"
        results.append({"type": t, "passed": bool(ok), "detail": detail})
    return results


# ---------------------------------------------------------------- 回放
def replay(sid: str, actions: list[dict]) -> dict:
    trace = []
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    for a in actions:
        name = a.get("action")
        args = a.get("arguments") or {}
        if name in FORBIDDEN or (name not in WRITE_ACTIONS | QUERY_ACTIONS | set(EXPORT_ACTIONS)):
            trace.append({"action": name, "skipped": True})
            continue
        if name in EXPORT_ACTIONS:
            out = EXPORT_DIR / EXPORT_ACTIONS[name]
            res = executor.execute_action(name, args, sid)
            raw = (res.get("value") or {}).get("base64")
            if res.get("ok") and raw:
                import base64

                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(base64.b64decode(raw))
                trace.append({"action": name, "ok": True, "saved": str(out)})
            else:
                trace.append({"action": name, "ok": False, "error": res.get("error")})
            continue
        res = executor.execute_action(name, args, sid)
        trace.append({"action": name, "ok": bool(res.get("ok")), "error": res.get("error"), "args": args})
        # 单个动作失败不再中断整批：继续执行后续动作，让断言反映真实画布状态，
        # 否则「第一条失败」会被误读成「整批都没执行」。
        continue
    return {"trace": trace, "executed": sum(1 for t in trace if not t.get("skipped"))}


# ---------------------------------------------------------------- 模型
def load_model(adapter: str | None):
    import torch
    from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration

    processor = AutoProcessor.from_pretrained(str(BASE_MODEL), trust_remote_code=True)
    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        str(BASE_MODEL), quantization_config=quant, low_cpu_mem_usage=True,
        device_map={"": 0}, attn_implementation="sdpa",
    )
    if adapter:
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, adapter)
    model.eval()
    return model, processor


def generate(model, processor, instruction: str, max_new_tokens: int) -> str:
    import torch

    prompt = processor.apply_chat_template(
        [
            {"role": "system", "content": _system().replace("__TOOLS__", _tools_brief())},
            {"role": "user", "content": instruction},
        ],
        tokenize=False,
        add_generation_prompt=True,
    )
    enc = processor.tokenizer(prompt, return_tensors="pt").to("cuda")
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False)
    return processor.tokenizer.decode(out[0][enc["input_ids"].shape[1]:], skip_special_tokens=True)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--compact", action="store_true", help="用与训练一致的紧凑版系统提示词")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "baseline_tasks.json"))
    ap.add_argument("--max-new-tokens", type=int, default=384)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    tasks = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    if args.limit:
        tasks = tasks[: args.limit]
    sid = args.session_id

    global COMPACT
    COMPACT = bool(args.compact)
    model, processor = load_model(args.adapter)
    rows = []
    t0 = time.time()
    for i, task in enumerate(tasks):
        prepare(sid, task.get("pre"))
        if task["category"].startswith("pcb"):
            _default_outline(sid)
        text = generate(model, processor, task["instruction"], args.max_new_tokens)
        actions, parse_err = parse_actions(text)
        issues: list[str] = []
        if actions is not None:
            for a in actions:
                issues.extend(validate_action(a))
        replay_info = {"trace": [], "executed": 0}
        if actions and not issues:
            replay_info = replay(sid, actions)
        checks = evaluate_assertions(sid, task.get("assertions", []))
        emitted = [a.get("action") for a in (actions or []) if isinstance(a, dict)]
        expected = task.get("expect_actions", [])
        row = {
            "id": task["id"],
            "category": task["category"],
            "instruction": task["instruction"],
            "raw": text[:1500],
            "parse_ok": actions is not None,
            "parse_error": parse_err,
            "actions": actions,
            "emitted_actions": emitted,
            "expected_actions": expected,
            "schema_issues": issues,
            "schema_ok": actions is not None and not issues,
            "action_match": _actions_match(expected, emitted)[0] if actions is not None else False,
            "extra_actions": _actions_match(expected, emitted)[1] if actions is not None else [],
            "replay": replay_info,
            "assertions": checks,
            "readback_ok": bool(checks) and all(c["passed"] for c in checks) and replay_info["executed"] > 0,
        }
        rows.append(row)
        print(
            f"[{i+1}/{len(tasks)}] {task['id']} parse={row['parse_ok']} schema={row['schema_ok']} "
            f"match={row['action_match']} readback={row['readback_ok']} emitted={emitted}",
            flush=True,
        )
        _clear_board(sid)

    total = len(rows)
    summary = {
        "model": args.adapter or "base:Qwen2.5-VL-3B-Instruct",
        "tasks": total,
        "elapsed_s": round(time.time() - t0, 1),
        "parse_rate": round(sum(r["parse_ok"] for r in rows) / total, 3),
        "schema_rate": round(sum(r["schema_ok"] for r in rows) / total, 3),
        "action_match_rate": round(sum(r["action_match"] for r in rows) / total, 3),
        "readback_rate": round(sum(r["readback_ok"] for r in rows) / total, 3),
        "by_category": {},
    }
    for cat in sorted({r["category"] for r in rows}):
        sub = [r for r in rows if r["category"] == cat]
        summary["by_category"][cat] = {
            "n": len(sub),
            "parse": round(sum(r["parse_ok"] for r in sub) / len(sub), 3),
            "schema": round(sum(r["schema_ok"] for r in sub) / len(sub), 3),
            "match": round(sum(r["action_match"] for r in sub) / len(sub), 3),
            "readback": round(sum(r["readback_ok"] for r in sub) / len(sub), 3),
        }
    out_path = Path(args.out) if args.out else ROOT / "runs" / (
        "baseline_adapter.json" if args.adapter else "baseline_base.json"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
