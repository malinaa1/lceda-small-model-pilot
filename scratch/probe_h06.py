"""H06（ldo_with_enable_softstart）器件引脚探针。

需要建的单子是：5V 进、3.3V 出、带 EN、还要软启动。
器件：RT9013-33GB + 输入/输出 1uF + EN 软启动 100nF + EN 上拉 10k + LED 限流 1k + 红灯。

未知项只有两个，必须先实测再落图：
  1. LED（C2286）竖直摆放时 1/2 脚谁在上——接反会让 GND 倒挂；
  2. 1k 电阻（C269704）是不是和 68k/10k 同一种水平符号。

用法：python scratch/probe_h06.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0bff81bf-8a78-41cc-8754-241a88a36243"

PARTS = [
    ("C47773", "U1", 600, 500, 0),
    ("C2762597", "C1", 300, 700, 0),
    ("C2762597", "C2", 900, 700, 0),
    ("C183163", "C3", 300, 400, 0),
    ("C269704", "R1", 900, 400, 0),
    ("C5879572", "R2", 600, 750, 0),
    ("C2286", "D1", 750, 350, 0),
]


def main() -> int:
    print("open_schematic:", executor.execute_action("open_schematic", {}, SID).get("ok"))
    print("clear:", clear_schematic(SID))
    for lcsc, des, x, y, rot in PARTS:
        r = executor.execute_action(
            "place_symbol",
            {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot},
            SID,
        )
        print(f"place {des:<3} {lcsc:<9} @({x},{y}) ok={r.get('ok')} {str(r.get('error') or '')[:70]}")

    print("\n=== 实际引脚 ===")
    for _, des, *_ in PARTS:
        r = executor.execute_action("get_schematic_component_pins", {"designator": des}, SID)
        for it in (r.get("value") or {}).get("items") or []:
            print(f"\n-- {des} anchor=({it.get('x')},{it.get('y')}) --")
            for p in it.get("pins") or []:
                print(f"   {p.get('pinNumber'):>3} {str(p.get('pinName','')):<8} "
                      f"({p.get('x')},{p.get('y')}) side={p.get('side')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
