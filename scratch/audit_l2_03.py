"""L2_03 现场对账：符号坐标 / 导线端点 / DRC 悬空项三者对齐。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"


def main() -> int:
    comps = (executor.execute_action("get_schematic_components", {}, SID).get("value") or {}).get("items", [])
    ports = [(c.get("name"), c.get("x"), c.get("y"), c.get("primitiveId")) for c in comps if not c.get("designator")]
    print("符号(非器件):")
    for p in ports:
        print("  ", p)

    wires = (executor.execute_action("get_schematic_wires", {}, SID).get("value") or {}).get("items", [])
    print(f"\n导线 {len(wires)} 条（net / 端点）:")
    for w in wires:
        line = w.get("line") or []
        pts = [(line[i], line[i + 1]) for i in range(0, len(line) - 1, 2)]
        print("  ", w.get("net"), pts, w.get("primitiveId"))

    r = executor.execute_action("run_sch_drc", {}, SID)
    det = ((r.get("value") or {}).get("details")) or []
    print(f"\nDRC 项 {len(det)}:")
    for d in det:
        print("  ", d.get("type"), d.get("rule"), [p.get("primitiveId") for p in (d.get("primitives") or [])])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
