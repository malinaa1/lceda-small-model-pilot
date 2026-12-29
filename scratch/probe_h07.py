"""探 H07 需要的 5 个新器件在嘉立创原理图符号里的真实引脚编号与几何。

为什么必须实探：lib_Device.getByLcscIds 的 pinNames 恒空，网上 pinout 也可能与 EDA 符号库不一致。

用法：python scratch/probe_h07.py <sid>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "166b9ec3-39e6-4063-a163-b7c27b30066a"

PARTS = [
    ("C2997434", "J1", 200, 700),   # HC-TYPE-C-16P-01A-O 卧贴 16P
    ("C17702041", "U1", 600, 700),  # TP4056 ESOP-8
    ("C504549", "U2", 900, 700),    # NE555 SOP-8
    ("C6515397", "BT1", 200, 400),  # BK-18650-PC4 电池座
    ("C22355741", "S1", 600, 400),  # SS-12D00-G3 单刀双掷拨动开关
]


def main() -> int:
    print("open_schematic:", executor.execute_action("open_schematic", {}, SID).get("ok"))
    print("clear:", clear_schematic(SID))

    for lcsc, des, x, y in PARTS:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": 0}, SID
        )
        print(f"place {des:<4} {lcsc:<11} @({x},{y}) ok={r.get('ok')} {str(r.get('error') or '')[:80]}")

    for _, des, _, _ in PARTS:
        r = executor.execute_action("get_schematic_component_pins", {"designator": des}, SID)
        items = (r.get("value") or {}).get("items") or []
        for it in items:
            print(f"\n== {des} primitiveId={it.get('primitiveId')} 锚点=({it.get('x')},{it.get('y')}) ==")
            for p in it.get("pins") or []:
                print(f"   {str(p.get('pinNumber')):>4} {str(p.get('pinName','')):<10} "
                      f"({p.get('x')},{p.get('y')}) side={p.get('side')} len={p.get('length')}")

    comps = executor.execute_action("get_schematic_components", {}, SID)
    print("\n组件:", json.dumps(
        [(i.get("designator"), i.get("supplierId")) for i in (comps.get("value") or {}).get("items") or []],
        ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
