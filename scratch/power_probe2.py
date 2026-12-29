"""决定性实验：power 符号连接点与导线端点完全重合（offset=0）是否报悬空。

对照 L2_03：VINA 符号 @(235,500) 与导线端点 (235,500) 完全重合却报 SHOWDANDLING；
          GND 同情形不报。这里在角落复现三种摆法，跑 DRC 对比，最后彻底清理。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
R10K = "C5879572"


def drc() -> dict:
    res = executor.execute_action("run_sch_drc", {}, SID)
    return res.get("value") or res


def show_drc(tag: str) -> list[str]:
    d = drc()
    details = d.get("details") or []
    marks = []
    for it in details:
        for p in it.get("primitives") or []:
            marks.append(f"{it.get('rule')}:{p.get('name')}")
    print(f"  [{tag}] passed={d.get('passed')} 问题={marks}")
    return marks


def cleanup(designators: list[str]) -> None:
    comps = (executor.execute_action("get_schematic_components", {}, SID).get("value") or {}).get("items") or []
    ids = [c["primitiveId"] for c in comps if (c.get("designator") or "") in designators]
    if ids:
        executor.execute_action("delete_schematic_primitives", {"type": "component", "primitiveIds": ids}, SID)
    # 删掉这些实验网络的所有导线（否则线会悬空，污染 DRC）
    wires = (executor.execute_action("get_schematic_wires", {}, SID).get("value") or {}).get("items") or []
    wids = [
        w["primitiveId"]
        for w in wires
        if str(w.get("net") or "").startswith(("TX_", "P0_", "P1_"))
    ]
    if wids:
        executor.execute_action("delete_schematic_primitives", {"type": "wire", "primitiveIds": wids}, SID)
    print(f"  清理器件 {ids} / 导线 {wids}")


def main() -> int:
    print("基线 DRC:"); show_drc("baseline")

    # 先清掉上一轮实验残留的两条悬空导线
    leftovers = ["d790866904757b3c", "7bf69123a90ab7fd"]
    r = executor.execute_action(
        "delete_schematic_primitives", {"type": "wire", "primitiveIds": leftovers}, SID
    )
    print("清残留导线:", json.dumps(r.get("value") or r.get("error"), ensure_ascii=False)[:160])
    print("清后 DRC:"); show_drc("after-clean")

    # 实验 A：power 样式、offset=0（符号连接点 = 导线端点，正对引脚延长线）
    cases = [
        ("TX_A", 900, 300, "power", 0, "P0_PWR"),
        ("TX_B", 900, 200, "gnd", 0, "P1_GND"),
    ]
    for des, x, y, style, off, net in cases:
        executor.execute_action(
            "place_symbol", {"lcsc": R10K, "designator": des, "x": x, "y": y, "rotation": 0}, SID
        )
        r = executor.execute_action(
            "attach_port",
            {"designator": des, "pin": "1", "net_name": net, "style": style, "offset": off},
            SID,
        )
        val = r.get("value") or {}
        print(f"  attach {des} {style} offset={off} ok={r.get('ok')} portAt={val.get('portAt')} points={val.get('points')}")
    print("实验 A（offset=0）DRC:"); marks = show_drc("offset0")

    cleanup(["TX_A", "TX_B"])
    print("清理后 DRC:"); show_drc("final")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
