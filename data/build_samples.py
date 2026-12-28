"""在真实嘉立创EDA中运行电路模板，生成并校验训练样本。

只记录在真实 EDA 中执行通过闸门验证的样本；失败样本写入失败日志，不进入训练集。
本脚本只负责生成数据，不启动训练。
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor
from actions.guard_gate import GateConfig, run_and_gate
from actions import planner
from eval.runner import _clear_board

SAMPLES_FILE = ROOT / "data" / "lceda_samples.jsonl"
FAILURES_FILE = ROOT / "data" / "lceda_sample_failures.jsonl"


def _append_jsonl(path: Path, obj: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _pin(session_id: str, designator: str, pin_number: str) -> tuple[int, int]:
    result = executor.execute_action("get_schematic_component_pins", {}, session_id)
    if not result.get("ok"):
        raise RuntimeError(f"读取 {designator} 引脚失败：{result.get('error')}")
    items = result.get("value", {}).get("items", [])
    for item in items:
        if item.get("designator") != designator and item.get("net") != designator:
            continue
        for p in item.get("pins", []):
            if p.get("pinNumber") == pin_number:
                return int(round(p["x"])), int(round(p["y"]))
    raise RuntimeError(f"未找到 {designator} 的 {pin_number} 引脚")


def _ortho(p1: tuple[int, int], p2: tuple[int, int]) -> list[list[int]]:
    """生成首尾相接的正交折线。"""
    if abs(p1[0] - p2[0]) < 1 or abs(p1[1] - p2[1]) < 1:
        return [[p1[0], p1[1]], [p2[0], p2[1]]]
    # 垂直优先：先上下、再左右，避免与相邻器件的水平导线贴近后合并。
    return [[p1[0], p1[1]], [p1[0], p2[1]], [p2[0], p2[1]]]


def _midpoint(p1: tuple[int, int], p2: tuple[int, int]) -> tuple[int, int]:
    return (p1[0] + p2[0]) // 2, (p1[1] + p2[1]) // 2


def _instruction(template: str, variant: int) -> str:
    texts = {
        "led_resistor": f"在原理图中绘制一个 LED 限流电路：VCC 经过限流电阻 R1 接到 LED 阳极，LED 阴极接地，并在 R1 与 LED 之间标注 LED_NET。变体 {variant}",
        "voltage_divider": f"在原理图中绘制一个电阻分压电路：VCC 经过 R1 和 R2 串联到 GND，R1 与 R2 之间作为 VOUT 并标注网络。变体 {variant}",
    }
    return texts[template]


def _placement_steps(layout: dict[str, Any]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = [{"action": "open_schematic", "arguments": {}}]
    comps = layout["components"]
    power = layout["power"]
    for c in comps:
        steps.append(
            {
                "action": "place_symbol",
                "arguments": {
                    "lcsc": c["lcsc"],
                    "designator": c["designator"],
                    "x": c["x"],
                    "y": c["y"],
                    "rotation": c.get("rotation", 0),
                },
            }
        )
    for p in power:
        steps.append(
            {
                "action": "add_power_port",
                "arguments": {"net_name": p["net"], "style": p["style"], "x": p["x"], "y": p["y"]},
            }
        )
    return steps


def _remaining_steps(layout: dict[str, Any], session_id: str) -> list[dict[str, Any]]:
    comps = layout["components"]
    nets = layout["nets"]
    net_labels = layout.get("net_labels", {})

    steps: list[dict[str, Any]] = []

    for conn in layout["connections"]:
        p1 = _pin(session_id, conn["from"], conn["from_pin"])
        p2 = _pin(session_id, conn["to"], conn["to_pin"])
        steps.append({"action": "add_wire", "arguments": {"points": _ortho(p1, p2), "net": conn.get("net", "")}})

    for label, conn in net_labels.items():
        p1 = _pin(session_id, conn["from"], conn["from_pin"])
        p2 = _pin(session_id, conn["to"], conn["to_pin"])
        x, y = _midpoint(p1, p2)
        steps.append({"action": "add_net_label", "arguments": {"net_name": label, "x": x, "y": y}})

    steps.append({"action": "import_netlist", "arguments": {"force": True}})
    for c in comps:
        pcb = c["pcb"]
        steps.append(
            {"action": "move_component", "arguments": {"designator": c["designator"], "x": pcb[0], "y": pcb[1]}}
        )
    return steps


def _layouts(template: str) -> list[dict[str, Any]]:
    if template == "led_resistor":
        variants = []
        for dx, dy in [(0, 0), (80, 0), (40, 70)]:
            variants.append(
                {
                    "components": [
                        {"lcsc": "C5879572", "designator": "R1", "x": 400 + dx, "y": 500 + dy, "pcb": [1800, 1800]},
                        {"lcsc": "C2286", "designator": "D1", "x": 700 + dx, "y": 500 + dy, "rotation": 180, "pcb": [2600, 1800]},
                    ],
                    "power": [
                        {"net": "VCC", "style": "power", "x": 300 + dx, "y": 650 + dy},
                        {"net": "GND", "style": "gnd", "x": 800 + dx, "y": 300 + dy},
                    ],
                    "connections": [
                        {"from": "VCC", "from_pin": "1", "to": "R1", "to_pin": "1", "net": "VCC"},
                        {"from": "R1", "from_pin": "2", "to": "D1", "to_pin": "1", "net": "LED_NET"},
                        {"from": "D1", "from_pin": "2", "to": "GND", "to_pin": "1", "net": "GND"},
                    ],
                    "net_labels": {"LED_NET": {"from": "R1", "from_pin": "2", "to": "D1", "to_pin": "1"}},
                    "nets": ["LED_NET"],
                }
            )
        return variants

    if template == "voltage_divider":
        variants = []
        for dx, dy in [(0, 0), (90, 0), (40, 60)]:
            variants.append(
                {
                    "components": [
                        {"lcsc": "C5879572", "designator": "R1", "x": 350 + dx, "y": 500 + dy, "pcb": [1800, 1800]},
                        {"lcsc": "C5879572", "designator": "R2", "x": 650 + dx, "y": 500 + dy, "pcb": [2600, 1800]},
                    ],
                    "power": [
                        {"net": "VCC", "style": "power", "x": 250 + dx, "y": 650 + dy},
                        {"net": "GND", "style": "gnd", "x": 750 + dx, "y": 300 + dy},
                    ],
                    "connections": [
                        {"from": "VCC", "from_pin": "1", "to": "R1", "to_pin": "1", "net": "VCC"},
                        {"from": "R1", "from_pin": "2", "to": "R2", "to_pin": "1", "net": "VOUT"},
                        {"from": "R2", "from_pin": "2", "to": "GND", "to_pin": "1", "net": "GND"},
                    ],
                    "net_labels": {"VOUT": {"from": "R1", "from_pin": "2", "to": "R2", "to_pin": "1"}},
                    "nets": ["VOUT"],
                }
            )
        return variants
    return []


def main(session_id: str, limit_per_template: int = 3) -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    gate = GateConfig(
        required_checks=["outline", "placement_inside_outline", "component_spacing", "drc"],
        allow_skip=False,
    )
    written = 0
    for template in ["led_resistor", "voltage_divider"]:
        layouts = _layouts(template)[:limit_per_template]
        for idx, layout in enumerate(layouts):
            _clear_board(session_id)
            placement = _placement_steps(layout)
            placement_ok = True
            for step in placement:
                res = executor.execute_action(step["action"], step["arguments"], session_id)
                if not res.get("ok"):
                    placement_ok = False
                    break
            if not placement_ok:
                _append_jsonl(FAILURES_FILE, {"id": f"{template}_{idx:02d}", "error": "placement_failed"})
                print("FAIL(placement)", template, idx)
                _clear_board(session_id)
                continue
            remaining = _remaining_steps(layout, session_id)
            for step in remaining:
                res = executor.execute_action(step["action"], step["arguments"], session_id)
                if not res.get("ok"):
                    placement_ok = False
                    break
            if not placement_ok:
                _append_jsonl(FAILURES_FILE, {"id": f"{template}_{idx:02d}", "error": "wire_or_import_failed"})
                print("FAIL(wire/import)", template, idx)
                _clear_board(session_id)
                continue
            route_steps = planner.plan_routes(session_id)
            for step in route_steps:
                res = executor.execute_action(step["action"], step["arguments"], session_id)
                if not res.get("ok"):
                    route_steps = [s for s in route_steps if s is not step]
            steps = placement + remaining + route_steps
            gate_result = run_and_gate(session_id, gate)
            result = {"ok": gate_result.get("ok"), "gate": gate_result.get("gate"), "verifier_report": gate_result.get("verifier_report"), "aborted": False}
            record = {
                "id": f"{template}_{idx:02d}",
                "instruction": _instruction(template, idx),
                "tools": steps,
                "template": template,
                "verified": bool(result.get("ok")),
                "aborted": result.get("aborted"),
                "gate": result.get("gate"),
                "timestamp": time.time(),
            }
            if result.get("ok"):
                _append_jsonl(SAMPLES_FILE, record)
                written += 1
                print("PASS", record["id"])
            else:
                _append_jsonl(FAILURES_FILE, record)
                print("FAIL", record["id"], json.dumps(result.get("gate"), ensure_ascii=False)[:300])
            _clear_board(session_id)
    print(f"done written={written}")


if __name__ == "__main__":
    sid = sys.argv[1] if len(sys.argv) > 1 else "574959b6-3e34-421e-bcbc-87fb8f1342f8"
    main(sid)
