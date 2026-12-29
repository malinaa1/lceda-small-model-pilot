"""探 H08 需要的新器件：100k 贴片电位器 + 10uF 0805 电容 的真实引脚几何。

为什么必须实探：lib_Device.getByLcscIds 的 pinNames 恒空，网上 pinout 与 EDA 符号库不一定一致。
电位器尤其关键 —— 三个脚的编号顺序、哪一个是抽头（wiper），决定了 555 的调速怎么接。

用法：python scratch/probe_h08.py <sid>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "12abac84-43d0-46ee-a5b9-83e5526955dc"

PARTS = [
    ("C5205024", "RV1", 400, 500),  # RM065-104 100k 贴片三脚电位器
    ("C377778", "CT1", 700, 500),   # CL21B106KOQNFNE 10uF 16V X7R 0805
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
