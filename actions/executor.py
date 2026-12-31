"""嘉立创EDA专业版动作执行器。

第一版只实现工程/会话/查询等已验证动作，其余动作在后续 M1 迭代中补齐。
所有写操作必须通过本模块执行，禁止直接拼命令，保证返回结构统一。
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from actions import geometry
from actions import pin_table

ROOT = Path(__file__).resolve().parent
TOOLS_FILE = ROOT / "tools.json"

# 原理图文档激活状态缓存与引脚网表快照缓存（加速连续原理图动作，写后真实回读保留）
_SCH_ACTIVE: set[str] = set()
_PIN_NETS_CACHE: dict[str, tuple[float, dict[str, str]]] = {}
PIN_NETS_CACHE_TTL = 60.0

EXE_CANDIDATES = [
    r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe",
]


def _exe() -> str:
    env = os.getenv("LCEDA_PRO_EXE")
    if env and Path(env).exists():
        return env
    for cand in EXE_CANDIDATES:
        if Path(cand).exists():
            return cand
    raise FileNotFoundError("未找到 lceda-pro.exe，请设置 LCEDA_PRO_EXE")


def cli(args: list[str], timeout_ms: int = 60000) -> dict[str, Any]:
    """运行 lceda-pro 命令并解析统一 JSON 返回。"""
    cmd = [_exe(), *args]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_ms / 1000,
    )
    stdout = proc.stdout.strip()
    try:
        data = json.loads(stdout)
    except Exception:
        data = {
            "ok": False,
            "error": {"code": "PARSE_ERROR", "message": stdout[:500] or proc.stderr[:500]},
        }
    if not data.get("ok"):
        data.setdefault("error", {"code": "CLI_ERROR", "message": proc.stderr[:500]})
    return data


def doctor() -> dict[str, Any]:
    return cli(["doctor"])


def list_sessions() -> dict[str, Any]:
    return cli(["session", "list"])


def open_headless(path: str | None = None) -> dict[str, Any]:
    args = ["open", "--headless", "true"]
    if path:
        args += ["--path", path]
    return cli(args)


def close_session(session_id: str, destroy: bool = True) -> dict[str, Any]:
    args = ["session", "close", "--session", session_id]
    if destroy:
        args += ["--destroy"]
    return cli(args)


def invoke(session_id: str, code: str, args: dict | None = None, timeout_ms: int = 120000) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lceda_action_") as tmp:
        code_file = Path(tmp) / "action.js"
        code_file.write_text(code, encoding="utf-8")
        cmd = ["invoke", "--session", session_id, "--code-file", str(code_file)]
        if args:
            cmd += ["--args", json.dumps(args, ensure_ascii=False)]
        cmd += ["--timeout", str(timeout_ms)]
        return cli(cmd, timeout_ms=timeout_ms + 5000)


def _js(name: str) -> str:
    path = ROOT / "scripts" / f"{name}.js"
    if not path.exists():
        raise NotImplementedError(f"动作脚本尚未实现：{name}")
    return path.read_text(encoding="utf-8")


def execute_action(action: str, arguments: dict, session_id: str | None = None) -> dict[str, Any]:
    """执行一个高层动作。会话相关动作不需要 session_id。"""
    if action == "list_sessions":
        return list_sessions()
    if action == "close_session":
        return close_session(arguments["session_id"], arguments.get("destroy", True))

    # 离线器件知识库：不依赖 EDA 会话，模型可随时查料号/手册卡片/通用设计规则
    if action in {"search_component", "get_component_spec"}:
        from actions import component_kb
        return component_kb.handle(action, arguments)

    if session_id is None:
        return {"ok": False, "error": {"code": "NO_SESSION", "message": "该动作需要 session_id"}}

    if action == "new_project":
        workspace_file = ROOT / "workspace.json"
        if workspace_file.exists():
            workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
            arguments = {**arguments, "team_uuid": workspace["team_uuid"], "folder_uuid": workspace["folder_uuid"]}

    if action in {"open_schematic", "open_pcb"}:
        workspace_file = ROOT / "workspace.json"
        if workspace_file.exists():
            workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
            key = "schematic_page_uuid" if action == "open_schematic" else "pcb_uuid"
            arguments = {**arguments, "document_uuid": workspace[key]}

    # 工程级 UUID 一律由服务端注入：32 位 hex 模型记不住，让它填就会编造出 8888…
    if action == "get_project_info":
        workspace_file = ROOT / "workspace.json"
        if workspace_file.exists() and not arguments.get("project_uuid"):
            workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
            arguments = {**arguments, "project_uuid": workspace["project_uuid"]}

    # PCB 查询与检查动作：统一确保当前激活的是 PCB 文档。
    pcb_query_actions = {
        "get_pcb_components",
        "get_pcb_tracks",
        "get_pcb_vias",
        "get_pcb_polylines",
        "get_pcb_netlist",
        "run_drc",
        "get_drc_result",
    }
    pcb_write_actions = {
        "set_board_outline",
        "place_footprint",
        "move_component",
        "add_via",
        "route_net",
        "route_path",
        "import_netlist",
        "change_footprint",
        "delete_primitives",
        "export_gerber",
        "export_bom",
        "export_step",
    }
    if action in pcb_query_actions or action in pcb_write_actions:
        open_result = execute_action("open_pcb", {}, session_id)
        if not open_result.get("ok"):
            return open_result
        if action in {"import_netlist", "change_footprint"}:
            workspace_file = ROOT / "workspace.json"
            if workspace_file.exists():
                workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
                arguments = {**arguments, "schematic_uuid": workspace["schematic_uuid"]}
        # 实测：PCB 上已有同位的旧封装时，importChanges(force) 会删旧但不建新，
        # 结果板上器件变 0 个、网表 netCount=0、route_net 报"锚点不足"。
        # 所以强制导入前先由服务端清空 PCB，保证从零重建（模型全程无感）。
        if action == "import_netlist" and arguments.get("force", True):
            invoke(session_id, _js("reset_pcb"), {})

    sch_actions = {
        "place_symbol",
        "add_wire",
        "add_net_label",
        "add_power_port",
        "get_schematic_components",
        "get_schematic_component_pins",
        "get_schematic_wires",
        "read_schematic_netlist",
        "delete_schematic_primitives",
        "run_sch_drc",
    }
    if action in sch_actions:
        # 原理图连续操作时复用文档激活状态（避免每次 openDocument + activateDocument + waitForDocumentReady）；
        # 若动作返回失败会自动重开激活并重试一次（见下方通用 invoke 分支），保证可靠。
        if session_id not in _SCH_ACTIVE:
            open_result = execute_action("open_schematic", {}, session_id)
            if not open_result.get("ok"):
                return open_result
            _SCH_ACTIVE.add(session_id)
        if action in {
            "add_net_label",
            "get_schematic_component_pins",
            "delete_schematic_primitives",
        }:
            workspace_file = ROOT / "workspace.json"
            if workspace_file.exists():
                workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
                arguments = {
                    **arguments,
                    "project_uuid": workspace["project_uuid"],
                    "schematic_name": workspace["schematic_name"],
                    "schematic_page_name": workspace["schematic_page_name"],
                }
        if action in {"place_symbol", "add_wire", "add_net_label", "add_power_port", "delete_schematic_primitives"}:
            _PIN_NETS_CACHE.pop(session_id, None)
    if session_id and (action.startswith("clear") or action.startswith("delete") or action.startswith("import")):
        _PIN_NETS_CACHE.pop(session_id, None)

    # 空气坐标硬拦：A4 图框 1170x825（单位 0.01inch）。模型常拍脑袋给 (2000,2000)，
    # 符号会飘到图框外悬空、看着"放成功了"其实零连接。这里直接拒绝，逼它放到引脚附近。
    if action in {"add_power_port", "add_net_label", "place_symbol"}:
        off_sheet = _coord_out_of_sheet(arguments)
        if off_sheet:
            return {
                "ok": False,
                "value": None,
                "error": {"code": "COORD_OUT_OF_SHEET", "message": off_sheet},
            }

    if action in {"change_footprint"}:
        _PIN_NETS_CACHE.pop(session_id, None)
        _SCH_ACTIVE.discard(session_id)
        return _change_footprint(session_id, arguments)

    if action in {"connect_pins", "connect_bus", "label_pin", "attach_port"}:
        if action != "attach_port":
            _PIN_NETS_CACHE.pop(session_id, None)
        return _semantic_sch_action(action, session_id, arguments)

    code = _js(action)
    res = invoke(session_id, code, arguments)
    if action == "open_schematic" and res.get("ok"):
        _SCH_ACTIVE.add(session_id)
    elif action == "open_pcb" or action in pcb_query_actions or action in pcb_write_actions:
        _SCH_ACTIVE.discard(session_id)
    # 若走了“缓存认为已激活”的快速路径但动作失败（文档可能被外部切换或失活），重开原理图并重试一次
    if (not res.get("ok")) and action in sch_actions and arguments.get("_retried") is not True:
        if action in {"place_symbol", "add_wire", "add_power_port",
                      "get_schematic_components", "get_schematic_component_pins",
                      "get_schematic_wires", "read_schematic_netlist"}:
            # 写动作仅在确认未创建时重开；只读查询幂等，失活重开后重读最安全。
            # 此前漏了只读查询，导致画布标签被切后 get_schematic_components 直接抛错中断批采集。
            _SCH_ACTIVE.discard(session_id)
            open_retry = execute_action("open_schematic", {}, session_id)
            if open_retry.get("ok"):
                _SCH_ACTIVE.add(session_id)
                res2 = invoke(session_id, code, arguments)
                if res2.get("ok"):
                    res = res2
                    if action in {"place_symbol", "add_wire", "add_power_port"}:
                        _PIN_NETS_CACHE.pop(session_id, None)
    # AGENT 闭环省 token：compact=true 时把整包网表 JSON 压成 {net: [designator.pin,...]}
    if action == "read_schematic_netlist" and arguments.get("compact") and res.get("ok"):
        raw = (res.get("value") or {}).get("netlist") or "{}"
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            data = {}
        nets_map: dict[str, list[str]] = {}
        pin_total = 0
        for comp in (data.get("components") or {}).values():
            des = (comp.get("props") or {}).get("Designator")
            if not des:
                continue
            for pnum, info in (comp.get("pinInfoMap") or {}).items():
                pin_total += 1
                net = info.get("net") or ""
                if net:
                    nets_map.setdefault(net, []).append(f"{des}.{pnum}")
        for k in nets_map:
            nets_map[k] = sorted(nets_map[k])
        res = {"ok": True, "value": {
            "netCount": len(nets_map), "pinTotal": pin_total,
            "connectedPinCount": sum(len(v) for v in nets_map.values()),
            "nets": nets_map,
        }, "error": None}
    # 会改变器件坐标/料号的动作之后，立即让坐标快照失效，避免下一步用旧坐标布线
    if action in {"place_symbol", "move_component", "delete_schematic_primitives", "clear_schematic",
                  "change_footprint", "open_schematic", "open_project"}:
        invalidate_comp_cache(session_id)
    return res


SHEET_W, SHEET_H = 1170.0, 825.0  # A4 图框，单位 0.01inch


def _coord_out_of_sheet(arguments: dict[str, Any]) -> str | None:
    """坐标落在 A4 图框外就返回原因；坐标缺失或不可解析不在此拦（交给动作自身校验）。"""
    try:
        x = float(arguments.get("x"))
        y = float(arguments.get("y"))
    except (TypeError, ValueError):
        return None
    if not (0 <= x <= SHEET_W and 0 <= y <= SHEET_H):
        return (
            f"坐标 ({x:g},{y:g}) 超出 A4 图框范围 "
            f"x∈[0,{SHEET_W:g}]、y∈[0,{SHEET_H:g}]；请放到目标器件引脚附近，不要凭猜测给大数"
        )
    return None


def _pin_xy(session_id: str, designator: str, pin_number: str) -> dict[str, Any]:
    """查一个器件某个引脚的端点坐标；找不到就返回错误对象。

    双通道，顺序是**先离线表、后 EDA API**：
      - 实测脚位表（actions/pin_table.py）是确定性的，一次查表 1 毫秒；
      - EDA 的 sch_SourcePin.getGeometry 在云端重载过的工程里会栈溢出，
        严重时不是报错而是**把调用挂死**（2026-12-30 实测：一次版面检查挂了 13 分钟没动静）。
    所以只要料号在表里就用表；表里没有才去问 API（新料号第一次用时的正常路径）。
    设 LCEDA_PIN_SOURCE=api 可强制走 API。
    """
    prefer_api = (os.environ.get("LCEDA_PIN_SOURCE") or "").strip().lower() == "api"
    if not prefer_api:
        got = _table_pin(session_id, designator, pin_number)
        if got:
            return {"ok": True, "value": got}

    res = execute_action("get_schematic_component_pins", {"designator": designator}, session_id)
    if res.get("ok"):
        item = next((c for c in res["value"]["items"] if c.get("designator") == designator), None)
        pin = next((p for p in (item or {}).get("pins") or [] if str(p.get("pinNumber")) == str(pin_number)), None)
        if pin:
            return {"ok": True, "value": {"x": int(pin["x"]), "y": int(pin["y"]), "side": pin.get("side")}}

    if prefer_api:
        got = _table_pin(session_id, designator, pin_number)
        if got:
            return {"ok": True, "value": got}

    # 两个通道都没有才报错，并把现场信息带上
    if not res.get("ok"):
        return {"ok": False, "error": {"code": "PIN_QUERY_FAILED", "message": str(res.get("error"))}}
    item = next((c for c in (res.get("value") or {}).get("items") or [] if c.get("designator") == designator), None)
    if not item:
        return {"ok": False, "error": {"code": "NOT_FOUND", "message": f"原理图里没有 {designator}"}}
    have = [p.get("pinNumber") for p in item.get("pins") or []]
    return {
        "ok": False,
        "error": {
            "code": "NO_SUCH_PIN",
            "message": f"{designator} 没有 {pin_number} 脚（引脚表未收录该料号，API 返回 {have}）",
        },
    }


# 会话级缓存：LCSC 料号表 + 器件坐标快照
_LCSC_CACHE: dict[str, dict[str, str]] = {}
_COMP_CACHE: dict[str, tuple[float, dict[str, dict[str, Any]]]] = {}
COMP_CACHE_TTL = 3.0  # 秒：布线过程中器件不会自己动，3 秒足够挡住成百次重复查询


def invalidate_comp_cache(session_id: str | None = None) -> None:
    """摆放/移动/删除器件之后调用，强制下次重新取坐标。"""
    if session_id is None:
        _COMP_CACHE.clear()
        _LCSC_CACHE.clear()
    else:
        _COMP_CACHE.pop(session_id, None)
        _LCSC_CACHE.pop(session_id, None)


def _comp_entries(session_id: str) -> dict[str, dict[str, Any]]:
    """{designator: {x, y, rotation, mirror, componentType}}，带 3 秒快照缓存。"""
    hit = _COMP_CACHE.get(session_id)
    if hit and time.time() - hit[0] <= COMP_CACHE_TTL:
        return hit[1]
    comps = execute_action("get_schematic_components", {}, session_id).get("value") or {}
    out: dict[str, dict[str, Any]] = {}
    for c in comps.get("items") or []:
        des = (c.get("designator") or (c.get("props") or {}).get("Designator") or "").strip()
        if not des:
            continue
        out[des] = {
            "x": c.get("x"),
            "y": c.get("y"),
            "rotation": c.get("rotation") or 0,
            "mirror": bool(c.get("mirror")),
            "componentType": c.get("componentType"),
        }
    _COMP_CACHE[session_id] = (time.time(), out)
    return out


def _lcsc_map(session_id: str, refresh: bool = False) -> dict[str, str]:
    """{designator: LCSC}，从网表 props.Supplier Part 提取（get_schematic_components 不带料号）。"""
    if not refresh and session_id in _LCSC_CACHE:
        return _LCSC_CACHE[session_id]
    raw = (execute_action("read_schematic_netlist", {}, session_id).get("value") or {}).get("netlist") or "{}"
    mapping: dict[str, str] = {}
    try:
        data = json.loads(raw or "{}")
    except Exception:
        data = {}
    for comp in (data.get("components") or {}).values():
        p = comp.get("props") or {}
        des = (p.get("Designator") or "").strip()
        lcsc = (p.get("Supplier Part") or "").strip()
        if des and lcsc:
            mapping[des] = lcsc
    _LCSC_CACHE[session_id] = mapping
    return mapping


def _table_pin(session_id: str, designator: str, pin_number: str) -> dict[str, Any] | None:
    """用实测脚位表算引脚坐标；表里没有该料号/角度就返回 None。"""
    entry = _comp_entries(session_id).get(designator)
    if not entry:
        return None
    lcsc = _lcsc_map(session_id).get(designator)
    got = pin_table.pin_xy(lcsc or "", entry["x"], entry["y"], entry["rotation"], pin_number, entry["mirror"])
    if got is None and not lcsc:
        got = pin_table.pin_xy(
            _lcsc_map(session_id, refresh=True).get(designator) or "",
            entry["x"], entry["y"], entry["rotation"], pin_number, entry["mirror"],
        )
    return got



LEAD = geometry.LEAD  # 引脚外侧引出长度，避免走线压到同一器件的另一个引脚


def _lead_point(pt: dict[str, Any], length: int = LEAD) -> list[int]:
    """转发到确定性几何内核 actions/geometry.py。"""
    return geometry.lead_point(pt, length)


WIRE_TRIES = 6


def _add_wire(session_id: str, points: list[list[int]], net: str | None, tries: int = WIRE_TRIES) -> dict[str, Any]:
    """导线创建带退避重试。

    实测（L2_06 v4）：完全相同的参数和位置，第一次调用连续 3 次返回
    "原理图导线创建失败"（sch_PrimitiveWire.create 返回 null），
    单独重放同一动作立刻成功 —— 是 EDA 侧偶发拒绝，不是几何冲突。
    所以导线这种高频写操作必须在动作层自带走重试，否则整条设计流程会随机翻车。
    """
    last: dict[str, Any] = {"ok": False, "error": {"code": "NO_ATTEMPT", "message": "未尝试"}}
    for i in range(tries):
        w = execute_action("add_wire", {"points": points, "net": net}, session_id)
        if w.get("ok"):
            return w
        last = w
        time.sleep(0.5 * (i + 1))
    return last


def _ortho_path(a: dict[str, Any], b: dict[str, Any]) -> list[list[int]]:
    """转发到确定性几何内核（外侧引出 + 竖直段贴目标引出点）。"""
    return geometry.ortho_path(a, b)


def _pin_nets_from_value(value: dict[str, Any]) -> dict[str, str]:
    raw = value.get("netlist") if isinstance(value, dict) else None
    try:
        data = json.loads(raw or "{}")
    except Exception:
        return {}
    out: dict[str, str] = {}
    for comp in (data.get("components") or {}).values():
        des = (comp.get("props") or {}).get("Designator")
        for num, info in (comp.get("pinInfoMap") or {}).items():
            out[f"{des}.{num}"] = (info.get("net") or "").strip()
    return out


def _pin_nets(session_id: str) -> dict[str, str]:
    """回读原理图网表，得到 {Designator.pin: net}。"""
    res = execute_action("read_schematic_netlist", {}, session_id)
    return _pin_nets_from_value(res.get("value") or {})


def _pin_nets_fast(session_id: str) -> dict[str, str]:
    """不重复 openDocument 的真实网表直读（要求原理图已激活或本调用内确保激活），用于写后真实回读。"""
    if session_id not in _SCH_ACTIVE:
        open_result = execute_action("open_schematic", {}, session_id)
        if open_result.get("ok"):
            _SCH_ACTIVE.add(session_id)
    res = invoke(session_id, _js("read_schematic_netlist"), {})
    if not res.get("ok"):
        # 兜底：可能原理图失活，重新走标准 open_schematic 路径读一次
        return _pin_nets(session_id)
    return _pin_nets_from_value(res.get("value") or {})


def _seg_hits_seg(p1, p2, q1, q2) -> bool:
    """转发到确定性几何内核。"""
    return geometry.seg_intersect(p1, p2, q1, q2)


def _pins_of_component(session_id: str, comp: dict[str, Any], lcsc_map: dict[str, str] | None = None) -> list[dict]:
    """取一个器件的引脚几何：料号在实测表里就用表，否则问 API。两处调用方共用，判定口径一致。"""
    des = (comp.get("designator") or (comp.get("props") or {}).get("Designator") or "").strip()
    if not des:
        return []
    prefer_api = (os.environ.get("LCEDA_PIN_SOURCE") or "").strip().lower() == "api"
    if not prefer_api:
        lcsc = (lcsc_map if lcsc_map is not None else _lcsc_map(session_id)).get(des)
        got = pin_table.pins_of(
            lcsc or "", int(comp.get("x") or 0), int(comp.get("y") or 0),
            int(comp.get("rotation") or 0), bool(comp.get("mirror")),
        )
        if got is None and not lcsc:
            got = pin_table.pins_of(
                (_lcsc_map(session_id, refresh=True).get(des) or ""),
                int(comp.get("x") or 0), int(comp.get("y") or 0),
                int(comp.get("rotation") or 0), bool(comp.get("mirror")),
            )
        if got:
            return got

    res = execute_action("get_schematic_component_pins", {"designator": des}, session_id)
    item = next(
        (x for x in ((res.get("value") or {}).get("items") or []) if x.get("designator") == des),
        None,
    )
    raw = (item or {}).get("pins") or []
    if raw:
        return raw
    lcsc = (lcsc_map if lcsc_map is not None else _lcsc_map(session_id)).get(des)
    return pin_table.pins_of(
        lcsc or "", int(comp.get("x") or 0), int(comp.get("y") or 0),
        int(comp.get("rotation") or 0), bool(comp.get("mirror")),
    ) or []


def _sch_obstacles(session_id: str) -> tuple[list[tuple[int, int, str]], list, list]:
    """收集原理图上所有引脚点、已有导线线段、器件本体，作为布线障碍。

    本体范围不能直接用引脚包围盒：引脚端点就在本体边缘上。
    实测符号几何（与 layout_check 同一套规则）：水平器件本体在引脚之间 x 内缩 6、上下各 8；
    竖直器件本体在引脚之间 y 内缩 6、左右各 8。
    """
    from actions.schematic_verifier import _wire_segments

    pins: list[tuple[int, int, str]] = []
    bodies: list[tuple[str, tuple[float, float, float, float]]] = []
    comps = (execute_action("get_schematic_components", {}, session_id).get("value") or {})
    lcsc_map = _lcsc_map(session_id)
    for c in comps.get("items", []):
        if c.get("componentType") == "sheet":
            continue
        des = (c.get("designator") or (c.get("props") or {}).get("Designator") or "").strip()
        if not des:
            continue
        raw_pins = _pins_of_component(session_id, c, lcsc_map)
        pts: list[tuple[float, float]] = []
        for p in raw_pins:
            try:
                pins.append((int(p["x"]), int(p["y"]), f"{des}.{p.get('pinNumber')}"))
                pts.append((float(p["x"]), float(p["y"])))
            except (KeyError, TypeError, ValueError):
                continue
        if len(pts) >= 2:
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            sx, sy = max(xs) - min(xs), max(ys) - min(ys)
            if sx >= sy:
                bodies.append((des, (min(xs) + 6, min(ys) - 8, max(xs) - 6, max(ys) + 8)))
            else:
                bodies.append((des, (min(xs) - 8, min(ys) + 6, max(xs) + 8, max(ys) - 6)))
    wires = (execute_action("get_schematic_wires", {}, session_id).get("value") or {})
    return pins, _wire_segments(wires), bodies


def _path_conflict(path: list[list[int]], pins, segs, endpoints: set[str], bodies=None) -> str | None:
    """转发到确定性几何内核。"""
    return geometry.path_conflict(path, pins, segs, endpoints, bodies)


def _path_candidates(a: dict[str, Any], b: dict[str, Any]) -> list[list[list[int]]]:
    """转发到确定性几何内核。"""
    return geometry.path_candidates(a, b)


def _semantic_sch_action(action: str, session_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """语义级原理图动作：模型只说"谁连谁"，坐标和正交路径由这里算。

    这些动作是为 3B 小模型设计的——它算不出引脚坐标（评测里 b12/b15/b16 全挂在这），
    但完全能说清"R1 的 2 脚连 R2 的 1 脚、网络叫 LINK"。
    """
    if action == "connect_bus":
        # 单干线 + T 接：把一个网络上的多个引脚接到同一条竖直干线上。
        # 为什么需要它：connect_pins 只能连两个引脚，多引脚同网时第 3 个引脚
        # 要么拉长线（与已有导线共线短路）要么退化成 join_net_via_port 各起标签，
        # 于是同一网络在图上散成 N 个符号、N 条互不相连的短线段（L2_03 OR_OUT 4 处、
        # L2_04 N2 2 处、L2_05 VIN5V 3 处都是这个原因）。
        raw = arguments.get("pins")
        net = arguments.get("net")
        if not isinstance(raw, list) or len(raw) < 3 or not net:
            return {
                "ok": False,
                "error": {"code": "BAD_ARGS", "message": "connect_bus 需要 pins（至少 3 个 'R1.1'）和 net"},
            }
        items: list[dict[str, Any]] = []
        for entry in raw:
            s = str(entry).strip()
            if "." not in s:
                return {"ok": False, "error": {"code": "BAD_ARGS", "message": f"pins 里 '{s}' 不是 Designator.pin 形式"}}
            des, pin = s.rsplit(".", 1)
            p = _pin_xy(session_id, des, pin)
            if not p.get("ok"):
                return p
            lx, ly = _lead_point(p["value"])
            items.append({"name": f"{des}.{pin}", "pin": [int(p["value"]["x"]), int(p["value"]["y"])], "lead": [int(lx), int(ly)]})

        nets_now = _pin_nets(session_id)
        names = {i["name"] for i in items}
        if all(nets_now.get(n) == net for n in names):
            return {"ok": True, "value": {"pins": sorted(names), "net": net, "mode": "already_connected"}, "error": None}

        gx = arguments.get("trunk_x")
        gx = int(gx) if gx is not None else min(i["lead"][0] for i in items)
        pins_all, segs, bodies_all = _sch_obstacles(session_id)

        def _bad(path: list[list[int]]) -> str | None:
            for k in range(len(path) - 1):
                a, b = tuple(path[k]), tuple(path[k + 1])
                for px, py, label in pins_all:
                    if label in names:
                        continue
                    if (px, py) in (a, b) or geometry.point_on_segment(px, py, a, b):
                        return f"段 {a}->{b} 压过别的引脚 {label}@({px},{py})"
                for bname, rect in bodies_all:
                    if geometry._seg_crosses_rect(a, b, rect):
                        return f"段 {a}->{b} 穿过 {bname} 本体 {rect}"
                for q1, q2 in segs:
                    if not geometry.seg_intersect(a, b, q1, q2):
                        continue
                    # 新线端点落在已有导线上属于正常 T 接/接入；穿越才算冲突
                    if geometry.point_on_segment(a[0], a[1], q1, q2) or geometry.point_on_segment(b[0], b[1], q1, q2):
                        continue
                    return f"段 {a}->{b} 穿越已有导线 {q1}->{q2}"
            return None

        ys = [i["lead"][1] for i in items]
        trunk = [[gx, min(ys)], [gx, max(ys)]]
        why = _bad(trunk)
        if why:
            return {"ok": False, "error": {"code": "NO_CLEAN_TRUNK", "message": f"干线 x={gx} 不干净：{why}"}}

        before = _pin_nets(session_id)
        drawn = []
        trunk_wire = _add_wire(session_id, trunk, net)
        if not trunk_wire.get("ok"):
            return trunk_wire
        drawn.append({"kind": "trunk", "points": trunk})
        for it in items:
            px, py = it["pin"]
            lx, ly = it["lead"]
            seg = [[px, py], [lx, ly]]
            if gx != lx:
                seg.append([gx, ly])
            if len(seg) < 2:
                continue
            why = _bad(seg)
            if why:
                return {"ok": False, "error": {"code": "NO_CLEAN_BRANCH", "message": f"{it['name']} 支路不干净：{why}"}}
            w = _add_wire(session_id, seg, net)
            if not w.get("ok"):
                return w
            drawn.append({"kind": "branch", "pin": it["name"], "points": seg})

        after = _pin_nets(session_id)
        on_net = {n for n in names if after.get(n) == net}
        stole = [
            p
            for p in set(before) | set(after)
            if before.get(p) and before.get(p) != net and after.get(p, "") != before.get(p)
        ]
        if len(on_net) != len(names) or stole:
            return {
                "ok": False,
                "error": {
                    "code": "READBACK_MISMATCH",
                    "message": (
                        f"接完回读 {net} 只到 {sorted(on_net)}（应 {sorted(names)}）"
                        + (f"，且改动了别的网络引脚 {stole}" if stole else "")
                    ),
                },
            }
        return {"ok": True, "value": {"net": net, "pins": sorted(names), "trunk_x": gx, "drawn": drawn}, "error": None}

    if action == "connect_pins":
        a_des, a_pin = arguments.get("a_designator"), str(arguments.get("a_pin"))
        b_des, b_pin = arguments.get("b_designator"), str(arguments.get("b_pin"))
        net = arguments.get("net")
        if not (a_des and a_pin and b_des and b_pin and net):
            return {
                "ok": False,
                "error": {"code": "BAD_ARGS", "message": "connect_pins 需要 a_designator/a_pin/b_designator/b_pin/net"},
            }
        pa, pb = _pin_xy(session_id, a_des, a_pin), _pin_xy(session_id, b_des, b_pin)
        # 一端不是器件而是「网络名」时按「引脚接网络」处理，不要直接报 NOT_FOUND。
        # 实测（L2 分压题）：模型发 connect_pins{b_designator:"GND", b_pin:"1", net:"GND"}，
        # 电气直觉完全正确（把 R2.2 接到 GND），只是工具集里没有「引脚→网络」这个动作。
        # 这里由服务端裁决：判定它是网络后自动改摆电源/地符号，模型不必知道该用哪个工具。
        if not (pa.get("ok") and pb.get("ok")):
            if not pa.get("ok") and not pb.get("ok"):
                return {
                    "ok": False,
                    "error": {
                        "code": "NOT_FOUND",
                        "message": (
                            f"两端都不是器件：a_designator={a_des}(a_pin={a_pin}) "
                            f"b_designator={b_des}(b_pin={b_pin})；"
                            "a/b 端要么填原理图里的位号，要么把整端换成网络名并把另一端留给器件"
                        ),
                    },
                }
            good_des, good_pin = (a_des, a_pin) if pa.get("ok") else (b_des, b_pin)
            bad_name = b_des if pa.get("ok") else a_des
            name_up = str(bad_name or "").upper()
            net_up = str(net or "").upper()
            common = {"GND", "AGND", "DGND", "PGND", "VCC", "VDD", "VIN", "VBAT", "VSS"}
            if not net or not (name_up == net_up or name_up in common or name_up.startswith("V")):
                return {
                    "ok": False,
                    "error": {
                        "code": "NOT_FOUND",
                        "message": (
                            f"{bad_name} 既不是原理图里的器件，也不像与 net 同名的电源网络"
                            f"（a_designator={a_des}, b_designator={b_des}, net={net}）"
                        ),
                    },
                }
            style = "gnd" if "GND" in name_up else "power"
            port = _semantic_sch_action(
                "attach_port",
                session_id,
                {
                    "designator": good_des,
                    "pin": good_pin,
                    "net_name": net,
                    "style": style,
                    "offset": int(arguments.get("offset", 40)),
                },
            )
            if not port.get("ok"):
                return port
            return {
                "ok": True,
                "value": {
                    "from": f"{good_des}.{good_pin}",
                    "to": f"{bad_name}",
                    "net": net,
                    "mode": "pin_to_net",
                    "degraded_to": "attach_port",
                    "port": port["value"],
                },
                "error": None,
            }
        # 生成-回读-回退：只靠几何避让无法保证不压到别的网络导线，
        # 所以每条候选路径都真的画上去、回读网表校验，不合格就删掉换下一条。
        # 若一端已经在目标网络上，正确做法不是拉一条横穿整图的长线（必然与已有导线共线短路），
        # 而是给另一端接同名网络标号 —— 电气等价，且符合真实原理图习惯。
        nets_now = _pin_nets(session_id)
        ea, eb = f"{a_des}.{a_pin}", f"{b_des}.{b_pin}"
        if net and nets_now.get(ea) == net and nets_now.get(eb) == net:
            return {
                "ok": True,
                "value": {"from": ea, "to": eb, "net": net, "mode": "already_connected"},
                "error": None,
            }
        # 显式 via="wire" 时不做符号降级，改为画实体线 T 接到已有导线。
        # 为什么需要：一个节点带支路的拓扑（L2_07 的 NODE_A 同时挂 R2 支路和 R3 主线）
        # 若走符号降级，同一网络会在图上散成多个孤立电源符号、节点隔空跳区，视觉割裂且
        # DRC 报重复标签；而全局电源网（GND/VCC）摆符号本就是真实原理图习惯，不受影响。
        want_wire = str(arguments.get("via") or "").lower() == "wire"
        if net and not want_wire:
            for near, far, des, pin in ((ea, eb, b_des, b_pin), (eb, ea, a_des, a_pin)):
                if nets_now.get(near) == net and nets_now.get(far) != net:
                    style = "gnd" if "GND" in str(net).upper() else "power"
                    port = _semantic_sch_action(
                        "attach_port",
                        session_id,
                        {
                            "designator": des,
                            "pin": pin,
                            "net_name": net,
                            "style": style,
                            "offset": int(arguments.get("offset", 40)),
                        },
                    )
                    if port.get("ok"):
                        return {
                            "ok": True,
                            "value": {
                                "from": ea,
                                "to": eb,
                                "net": net,
                                "mode": "join_net_via_port",
                                "joined": far,
                                "port": port["value"],
                            },
                            "error": None,
                        }

        candidates = _path_candidates(pa["value"], pb["value"])
        before = _pin_nets(session_id)
        expect_a, expect_b = f"{a_des}.{a_pin}", f"{b_des}.{b_pin}"
        # 先做本地几何避障：嘉立创导线只要几何相交就电气相连，
        # 而一旦画上去，线会被合并进已有图元、删除无法恢复，所以必须在画之前筛掉冲突路径。
        pins, segs, bodies = _sch_obstacles(session_id)
        endpoints = {expect_a, expect_b}
        clean, rejected = [], []
        for cand in candidates:
            why = _path_conflict(cand, pins, segs, endpoints, bodies)
            if why:
                rejected.append(why)
            else:
                clean.append(cand)
        if not clean:
            return {
                "ok": False,
                "error": {
                    "code": "NO_CLEAN_PATH",
                    "message": f"{expect_a}->{expect_b} 找不到不压线不压脚的路径，冲突：{rejected}",
                },
            }
        last_err = None
        for idx, cand in enumerate(clean):
            wire = _add_wire(session_id, cand, net)
            if not wire.get("ok"):
                last_err = wire.get("error")
                continue
            after = _pin_nets(session_id)
            good = net and after.get(expect_a, "") == net and after.get(expect_b, "") == net
            if good:
                # 关键判据：原本已经属于别的网络的引脚，归属不许被这条线改动。
                # （短路时整网会被改名成目标网络，被吞的引脚看起来也"等于 net"，
                #  所以不能只看两端引脚是不是等于 net。）
                stole = [
                    p for p in set(before) | set(after)
                    if before.get(p) and before.get(p) != net and after.get(p, "") != before.get(p)
                ]
                if stole:
                    good = False
                    last_err = {
                        "code": "NET_SHORT",
                        "message": f"候选路径 {idx} 改动了别的网络引脚 {stole}（{[(p, before.get(p), after.get(p)) for p in stole]}），判定为短路",
                    }
            if not good:
                wid = (wire.get("value") or {})
                wid = wid.get("primitiveId") or wid.get("id") if isinstance(wid, dict) else wid
                if wid:
                    execute_action(
                        "delete_schematic_primitives",
                        {"type": "wire", "primitiveIds": [wid]},
                        session_id,
                    )
                if not last_err:
                    last_err = {
                        "code": "READBACK_MISMATCH",
                        "message": f"候选路径 {idx} 回读后 {expect_a}={after.get(expect_a)!r}、{expect_b}={after.get(expect_b)!r}，不等于 {net!r}",
                    }
                continue
            out = {"from": f"{a_des}.{a_pin}", "to": f"{b_des}.{b_pin}", "net": net, "points": cand, "wire": wire["value"], "path_try": idx}
            break
        else:
            return {"ok": False, "error": last_err or {"code": "CONNECT_FAILED", "message": "所有候选路径都未通过回读"}}
        if arguments.get("label"):
            path = cand
            mid = [(path[0][0] + path[1][0]) // 2, (path[0][1] + path[1][1]) // 2]
            lab = execute_action("add_net_label", {"net_name": net, "x": mid[0], "y": mid[1]}, session_id)
            out["label"] = lab.get("value") if lab.get("ok") else lab.get("error")
        return {"ok": True, "value": out, "error": None}

    if action == "label_pin":
        des, pin = arguments.get("designator"), str(arguments.get("pin"))
        net = arguments.get("net_name")
        if not (des and pin and net):
            return {"ok": False, "error": {"code": "BAD_ARGS", "message": "label_pin 需要 designator/pin/net_name"}}
        p = _pin_xy(session_id, des, pin)
        if not p.get("ok"):
            return p
        x, y, side = p["value"]["x"], p["value"]["y"], p["value"]["side"]
        # lead>0 时先引一段短线到空白处再打标签：SOT 这类密集引脚（间距 10）直接压标签
        # 会盖住相邻引脚，官方 DRC 报 ONENETNAME（一个节点两个网络名）。
        lead = int(arguments.get("lead", 0))
        off = int(arguments.get("offset", 0))
        if lead > 0:
            if side == "right":
                ex, ey, pts = x + lead, y + off, [[x, y], [x + lead, y], [x + lead, y + off]]
            elif side in {"bottom", "down"}:
                ex, ey, pts = x + off, y - lead, [[x, y], [x, y - lead], [x + off, y - lead]]
            elif side in {"top", "up"}:
                ex, ey, pts = x + off, y + lead, [[x, y], [x, y + lead], [x + off, y + lead]]
            else:
                ex, ey, pts = x - lead, y + off, [[x, y], [x - lead, y], [x - lead, y + off]]
            if off == 0:
                pts = [[x, y], [ex, ey]]
            w = _add_wire(session_id, pts, net)
            if not w.get("ok"):
                return w
        else:
            ex, ey, pts = x, y, None
        lab = execute_action("add_net_label", {"net_name": net, "x": ex, "y": ey}, session_id)
        if not lab.get("ok"):
            return lab
        return {
            "ok": True,
            "value": {"designator": des, "pin": pin, "net_name": net, "at": [ex, ey],
                      "lead": lead, "offset": off, "points": pts},
            "error": None,
        }

    # attach_port：在引脚外侧摆电源/地符号，并把它连到该引脚
    des, pin = arguments.get("designator"), str(arguments.get("pin"))
    style = arguments.get("style") or "power"
    net = arguments.get("net_name")
    if not (des and pin and net):
        return {"ok": False, "error": {"code": "BAD_ARGS", "message": "attach_port 需要 designator/pin/net_name"}}
    if style not in {"power", "gnd", "agnd", "pgnd"}:
        return {"ok": False, "error": {"code": "BAD_ARGS", "message": f"style 只能是 power/gnd/agnd/pgnd，收到 {style}"}}
    p = _pin_xy(session_id, des, pin)
    if not p.get("ok"):
        return p
    x, y, side = p["value"]["x"], p["value"]["y"], p["value"]["side"]
    off = int(arguments.get("offset", 40))
    if off == 0:
        off = 40
    if side == "left":
        px, py, pts = x - 40, y + off, [[x, y], [x - 40, y], [x - 40, y + off]]
    elif side == "right":
        px, py, pts = x + 40, y + off, [[x, y], [x + 40, y], [x + 40, y + off]]
    elif side in {"bottom", "down"}:
        px, py, pts = x + off, y - 40, [[x, y], [x, y - 40], [x + off, y - 40]]
    else:
        px, py, pts = x + off, y + 40, [[x, y], [x, y + 40], [x + off, y + 40]]
    target = f"{des}.{pin}"

    # before 优先复用上一次 attach_port 写后真实回读的快照（TTL 60s 兜底；其它写画布动作均已主动清空该缓存）
    cached_before = _PIN_NETS_CACHE.get(session_id)
    if cached_before and time.time() - cached_before[0] <= PIN_NETS_CACHE_TTL:
        before = cached_before[1]
    else:
        before = _pin_nets_fast(session_id)
        _PIN_NETS_CACHE[session_id] = (time.time(), dict(before))

    # 若原理图未激活先确保激活，然后一次 invoke 完成“放端口 + 画线（内部退避重试 + 失败自删端口）”
    if session_id not in _SCH_ACTIVE:
        open_result = execute_action("open_schematic", {}, session_id)
        if not open_result.get("ok"):
            return open_result
        _SCH_ACTIVE.add(session_id)
    draw = invoke(session_id, _js("attach_port_draw"), {
        "net_name": net, "style": style, "px": px, "py": py, "points": pts, "tries": WIRE_TRIES,
    })
    if not draw.get("ok"):
        _PIN_NETS_CACHE.pop(session_id, None)
        return draw
    dval = draw.get("value") or {}
    port_val, wire_val = dval.get("port"), dval.get("wire")

    # 写后真实回读（绝不伪造、绝不省略）：目标脚归到 net 且不得改动其它已连网络引脚
    after = _pin_nets_fast(session_id)
    stolen = [
        p for p in set(before) | set(after)
        if p != target and before.get(p) and before.get(p) != net and after.get(p, "") != before.get(p)
    ]
    if after.get(target) != net or stolen:
        wid = (wire_val or {}).get("primitiveId") or (wire_val or {}).get("id")
        if wid:
            execute_action("delete_schematic_primitives", {"type": "wire", "primitiveIds": [wid]}, session_id)
        pid = (port_val or {}).get("primitiveId")
        if pid:
            execute_action("delete_schematic_primitives", {"type": "component", "primitiveIds": [pid]}, session_id)
        _PIN_NETS_CACHE.pop(session_id, None)
        return {
            "ok": False,
            "error": {
                "code": "NET_SHORT",
                "message": f"attach_port 回读失败：{target}={after.get(target)!r}（应为 {net!r}），被改动引脚={stolen}；已回滚",
            },
        }
    _PIN_NETS_CACHE[session_id] = (time.time(), dict(after))
    return {
        "ok": True,
        "value": {"designator": des, "pin": pin, "net_name": net, "style": style,
                  "portAt": [px, py], "points": pts, "port": port_val, "wire": wire_val},
        "error": None,
    }


def _change_footprint(session_id: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """换封装：改原理图器件（真源）→ 导网表 → PCB 封装跟着变。

    实测结论：只在 PCB 侧删旧器件再放新封装，`importChanges` 会按原理图把封装覆盖回原值；
    反过来先改原理图料号再导入，PCB 侧封装真的会变成新封装，且网络保持连接。
    """
    designator = arguments.get("designator")
    lcsc = arguments.get("lcsc")
    if not designator or not lcsc:
        return {"ok": False, "error": {"code": "BAD_ARGS", "message": "change_footprint 需要 designator 与 lcsc"}}

    sch = execute_action("get_schematic_components", {}, session_id)
    if not sch.get("ok"):
        return sch
    before = next((c for c in sch["value"]["items"] if c.get("designator") == designator), None)
    if not before:
        return {"ok": False, "error": {"code": "NOT_FOUND", "message": f"原理图里找不到 {designator}"}}

    old_pcb = execute_action("get_pcb_components", {}, session_id)
    old_fp = None
    if old_pcb.get("ok"):
        old_item = next((c for c in old_pcb["value"]["items"] if c.get("designator") == designator), None)
        if old_item:
            old_fp = (old_item.get("footprint") or {}).get("name")

    deleted = execute_action(
        "delete_schematic_primitives",
        {"type": "component", "primitiveIds": [before["primitiveId"]]},
        session_id,
    )
    if not deleted.get("ok"):
        return deleted

    placed = execute_action(
        "place_symbol",
        {
            "lcsc": lcsc,
            "designator": designator,
            "x": before["x"],
            "y": before["y"],
            "rotation": before.get("rotation") or 0,
        },
        session_id,
    )
    if not placed.get("ok"):
        return placed

    imported = execute_action("import_netlist", {"force": True}, session_id)
    if not imported.get("ok"):
        return imported

    pcb = execute_action("get_pcb_components", {}, session_id)
    after = None
    if pcb.get("ok"):
        item = next((c for c in pcb["value"]["items"] if c.get("designator") == designator), None)
        if item:
            after = {
                "primitiveId": item["primitiveId"],
                "footprint": (item.get("footprint") or {}).get("name"),
                "x": item["x"],
                "y": item["y"],
                "rotation": item["rotation"],
                "pads": [(p["padNumber"], p["net"]) for p in item["pads"]],
            }

    nets_ok = bool(after) and any(net for _, net in after["pads"])
    changed = bool(after) and after["footprint"] != old_fp
    return {
        "ok": changed and nets_ok,
        "value": {
            "designator": designator,
            "lcsc": lcsc,
            "footprintBefore": old_fp,
            "after": after,
            "footprintChanged": changed,
            "netsKept": nets_ok,
        },
        "error": None
        if changed and nets_ok
        else {"code": "NOT_APPLIED", "message": f"封装未变化或网络丢失（before={old_fp}, after={after}）"},
    }


def load_tools() -> list[dict]:
    return json.loads(TOOLS_FILE.read_text(encoding="utf-8"))

