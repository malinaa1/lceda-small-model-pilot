"""修复项闭环自检：每一条修复都必须在真实 EDA 里被观察到。

运行方式：
    python eval/verify_fixes.py <session_id>

检查项：
  T1 tools.json 与 scripts/ 一一对应
  T2 PCB 悬空端点检测真的能报出悬空线（之前恒为 pass）
  T3 planner 先摆位（移动/旋转）再走 45 度折线，且能过 PCB 闸门
  T4 原理图闸门：合格电路全过；断线 / 越框 / 重叠必须被拦下
  T5 eval/tasks.json 用真实料号后仍能跑通（由 runner 单独跑，这里只校验料号非临时码）
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor, planner, schematic_verifier, verifier  # noqa: E402
from eval.runner import _clear_board  # noqa: E402

RESULTS: list[dict] = []


def record(name: str, passed: bool, detail) -> None:
    RESULTS.append({"check": name, "passed": bool(passed), "detail": detail})
    print(("PASS " if passed else "FAIL ") + name)


def _ok(res: dict) -> dict:
    if not res.get("ok"):
        raise RuntimeError(f"动作失败：{res.get('error')}")
    return res.get("value")


def t1_tool_script_consistency() -> None:
    tools = json.loads((ROOT / "actions" / "tools.json").read_text(encoding="utf-8"))
    tool_names = {t["name"] for t in tools}
    script_names = {p.stem for p in (ROOT / "actions" / "scripts").glob("*.js")}
    # 这两个动作直接走 CLI 子命令（session list / session close），本来就没有 JS 脚本。
    # change_footprint 是 Python 侧复合动作（改原理图料号 → 导网表），也只有一个"动作"入口。
    cli_native = {"list_sessions", "close_session", "change_footprint"}
    only_in_tools = sorted(tool_names - script_names - cli_native)
    only_in_scripts = sorted(script_names - tool_names)
    record(
        "T1 tools.json ↔ scripts 一一对应",
        not only_in_tools and not only_in_scripts,
        {"tools": len(tool_names), "scripts": len(script_names), "cli_native": sorted(cli_native),
         "only_in_tools": only_in_tools, "only_in_scripts": only_in_scripts},
    )


def t2_pcb_dangling(sid: str) -> None:
    _clear_board(sid)
    _ok(executor.execute_action("place_footprint", {"lcsc": "C5879572", "designator": "R1", "x": 1800, "y": 1800}, sid))
    _ok(executor.execute_action("move_component", {"designator": "R1", "x": 1800, "y": 1800}, sid))
    comps = _ok(executor.execute_action("get_pcb_components", {}, sid))
    pads = comps["items"][0]["pads"]
    p1, p2 = pads[0], pads[1]
    # 一条正常连接两个焊盘的线
    _ok(executor.execute_action("route_path", {
        "net": p1["net"] or "N$1", "width": 10, "layer": 1,
        "points": [[p1["x"], p1["y"]], [p2["x"], p1["y"]], [p2["x"], p2["y"]]],
    }, sid))
    report1 = verifier.verify_pcb(sid)
    dangling1 = next(f for f in report1["findings"] if f["check"] == "dangling_tracks")

    # 故意挂一根没接到任何东西的飞线
    _ok(executor.execute_action("route_path", {
        "net": "DUMMY_FLOAT", "width": 10, "layer": 1,
        "points": [[2300, 2600], [2900, 2600]],
    }, sid))
    report2 = verifier.verify_pcb(sid)
    dangling2 = next(f for f in report2["findings"] if f["check"] == "dangling_tracks")
    _clear_board(sid)

    passed = (
        dangling1["status"] == "pass"
        and dangling2["status"] == "warn"
        and "2 个" in dangling2["message"]
    )
    record("T2 PCB 悬空端点可被检出", passed, {"clean": dangling1, "floating": dangling2})


def t3_planner_45deg(sid: str) -> None:
    _clear_board(sid)
    _ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R1", "x": 400, "y": 500}, sid))
    _ok(executor.execute_action("place_symbol", {"lcsc": "C2286", "designator": "D1", "x": 700, "y": 500, "rotation": 180}, sid))
    r2 = next(p for p in _ok(executor.execute_action("get_schematic_component_pins", {"designator": "R1"}, sid))["items"][0]["pins"] if p["pinNumber"] == "2")
    d1 = next(p for p in _ok(executor.execute_action("get_schematic_component_pins", {"designator": "D1"}, sid))["items"][0]["pins"] if p["pinNumber"] == "1")
    _ok(executor.execute_action("add_wire", {"points": [[r2["x"], r2["y"]], [d1["x"], r2["y"]], [d1["x"], d1["y"]]], "net": "LED_NET"}, sid))
    _ok(executor.execute_action("import_netlist", {"force": True}, sid))
    # 故意把两个器件放成错位（R1 左下、D1 右上一百多 mil），逼规划器先摆位再用 45° 折线连通
    _ok(executor.execute_action("move_component", {"designator": "R1", "x": 1800, "y": 1800}, sid))
    _ok(executor.execute_action("move_component", {"designator": "D1", "x": 2600, "y": 1985}, sid))

    bounds = planner.board_bounds(sid)
    layout_steps = planner.plan_layout(sid)
    for step in layout_steps:
        _ok(executor.execute_action(step["action"], step["arguments"], sid))
    steps = planner.plan_routes(sid)
    executed = []
    for step in steps:
        res = executor.execute_action(step["action"], step["arguments"], sid)
        executed.append({
            "net": step["arguments"]["net"],
            "points": step["arguments"]["points"],
            "ok": bool(res.get("ok")),
            "error": res.get("error"),
        })

    tracks = _ok(executor.execute_action("get_pcb_tracks", {}, sid))["items"]
    angles = []
    for t in tracks:
        dx = float(t["endX"]) - float(t["startX"])
        dy = float(t["endY"]) - float(t["startY"])
        if abs(dx) < 0.01 and abs(dy) < 0.01:
            continue
        angles.append(round(__import__("math").degrees(__import__("math").atan2(dy, dx)) % 180, 1))
    illegal = [a for a in angles if min(abs(a - k) for k in (0, 45, 90, 135)) > 1.0]

    report = verifier.verify_pcb(sid)
    status = {f["check"]: f["status"] for f in report["findings"]}
    drc_ok = status.get("drc") == "pass"
    angle_ok = status.get("trace_angle") == "pass"
    diag = {f["check"]: f["message"] for f in report["findings"] if f["check"].startswith("trace_angle")}
    _clear_board(sid)

    passed = bool(steps) and not illegal and all(e["ok"] for e in executed) and drc_ok and angle_ok
    record("T3 planner 先摆位再走 45° 折线，DRC 通过", passed, {
        "bounds": bounds,
        "layout_steps": [s["arguments"] for s in layout_steps],
        "planned_steps": len(steps),
        "executed": executed,
        "track_count": len(tracks),
        "angles": angles,
        "illegal_angles": illegal,
        "trace_angle": diag,
        "drc": status.get("drc"),
    })


def _led_circuit(sid: str) -> None:
    """DRC 最干净的画法：引脚间导线 + 标签压在引脚上命名电源网络。"""
    _ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R1", "x": 400, "y": 500}, sid))
    _ok(executor.execute_action("place_symbol", {"lcsc": "C2286", "designator": "D1", "x": 700, "y": 500, "rotation": 180}, sid))
    _ok(executor.execute_action("add_net_label", {"net_name": "VCC", "x": 380, "y": 500}, sid))
    _ok(executor.execute_action("add_net_label", {"net_name": "GND", "x": 720, "y": 500}, sid))
    _ok(executor.execute_action("add_wire", {"points": [[420, 500], [680, 500]], "net": "LED_NET"}, sid))
    _ok(executor.execute_action("add_net_label", {"net_name": "LED_NET", "x": 550, "y": 500}, sid))


def t4_schematic_gates(sid: str) -> None:
    # (a) 合格电路：全部闸门应通过
    _clear_board(sid)
    _led_circuit(sid)
    good = schematic_verifier.verify_schematic(sid)
    good_status = {f["check"]: f["status"] for f in good["findings"]}

    # (b) 断线：只剩一根导线，悬空引脚必须被拦下
    _clear_board(sid)
    _ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R1", "x": 400, "y": 500}, sid))
    _ok(executor.execute_action("place_symbol", {"lcsc": "C2286", "designator": "D1", "x": 700, "y": 500, "rotation": 180}, sid))
    _ok(executor.execute_action("add_wire", {"points": [[420, 500], [680, 500]], "net": "LED_NET"}, sid))
    broken = schematic_verifier.verify_schematic(sid)
    broken_status = {f["check"]: f["status"] for f in broken["findings"]}

    # (c) 越框：把器件放到图框外
    _clear_board(sid)
    _ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R9", "x": 1400, "y": 500}, sid))
    outside = schematic_verifier.verify_schematic(sid)
    outside_status = {f["check"]: f["status"] for f in outside["findings"]}

    # (d) 重叠：两个器件放同一坐标
    _clear_board(sid)
    _ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R1", "x": 400, "y": 500}, sid))
    _ok(executor.execute_action("place_symbol", {"lcsc": "C5879572", "designator": "R2", "x": 400, "y": 500}, sid))
    overlap = schematic_verifier.verify_schematic(sid)
    overlap_status = {f["check"]: f["status"] for f in overlap["findings"]}
    _clear_board(sid)

    passed = (
        good["ok"]
        and good_status.get("sch_drc_errors") == "pass"
        and broken_status.get("sch_dangling_pins") == "fail"
        and outside_status.get("sch_inside_frame") == "fail"
        and overlap_status.get("sch_component_overlap") == "fail"
    )
    record("T4 原理图五闸门可拦下断线/越框/重叠", passed, {
        "good": good_status,
        "broken": broken_status,
        "outside": outside_status,
        "overlap": overlap_status,
    })


def t5_no_temp_part_codes() -> None:
    bad = []
    for path in [ROOT / "eval" / "tasks.json", ROOT / "data" / "lceda_samples.jsonl"]:
        text = path.read_text(encoding="utf-8")
        if "C9900" in text:
            bad.append(str(path))
    record("T5 任务与样本不含 C99000xxxxx 临时码", not bad, bad or "clean")


def _pick_session() -> str:
    """优先命令行参数 / 环境变量，否则取 session list 里第一个存活的**可见**会话。"""
    env = os.getenv("LCEDA_SESSION")
    if env:
        return env
    try:
        data = executor.cli(["session", "list"])
        sessions = data.get("value") or data.get("sessions") or []
        alive = [s for s in sessions if s.get("status") == "alive"]
        visible = [s for s in alive if not s.get("headless")]
        for s in (visible or alive):
            sid = s.get("sessionId") or s.get("session_id") or s.get("id")
            if sid:
                return sid
    except Exception:
        pass
    raise SystemExit("找不到可用的 EDA 会话，请显式传入 session_id 或设置 LCEDA_SESSION")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sid = sys.argv[1] if len(sys.argv) > 1 else _pick_session()
    t1_tool_script_consistency()
    t5_no_temp_part_codes()
    t2_pcb_dangling(sid)
    t3_planner_45deg(sid)
    t4_schematic_gates(sid)
    summary = {
        "ok": all(r["passed"] for r in RESULTS),
        "checks": RESULTS,
    }
    out = ROOT / "runs" / "verify_fixes.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": summary["ok"], "checks": [(r["check"], r["passed"]) for r in RESULTS]}, ensure_ascii=False, indent=1))
    return 0 if summary["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

