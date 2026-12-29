"""探明 RT9013-33GB（C47773, SOT-23-5）在嘉立创原理图里的真实引脚编号与几何。

为什么必须实探：lib_Device.getByLcscIds 返回的 pinNames 是空数组（符号是 uuid 引用），
网上查到的 pinout 也可能与 EDA 符号库不一致。放进去读坐标是唯一可靠的办法。

用法：python scratch/probe_rt9013.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "a923bf52-cbd3-4dc9-a7db-f821b0fb42f9"


def main() -> int:
    op = executor.execute_action("open_schematic", {}, SID)
    print("open_schematic:", op.get("ok"))
    print("clear:", clear_schematic(SID))

    for lcsc, des, x in (("C47773", "U1", 600), ("C183163", "C1", 320), ("C2762597", "C2", 900)):
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": 500, "rotation": 0}, SID
        )
        print(f"place {des} {lcsc} @({x},500): ok={r.get('ok')} {str(r.get('error') or '')[:90]}")

    pins, segs, bodies = executor._sch_obstacles(SID)
    print(f"\n_sch_obstacles: 引脚 {len(pins)} / 线 {len(segs)} / 本体 {len(bodies)}")

    # 原始返回诊断：_sch_obstacles 空了，得看是 action 空还是 key 名不对
    import json

    comps = executor.execute_action("get_schematic_components", {}, SID)
    print("\nget_schematic_components -> ok=", comps.get("ok"),
          " value_type=", type(comps.get("value")).__name__)
    print("  ", json.dumps(comps.get("value"), ensure_ascii=False)[:400])
    for des in ("U1", "C1", "C2"):
        r = executor.execute_action("get_schematic_component_pins", {"designator": des}, SID)
        items = (r.get("value") or {}).get("items") or []
        for it in items:
            print(f"\n== {des}  primitiveId={it.get('primitiveId')} 锚点=({it.get('x')},{it.get('y')}) ==")
            for p in it.get("pins") or []:
                print(f"   {p.get('pinNumber'):>3} {p.get('pinName','')!s:<10} "
                      f"({p.get('x')},{p.get('y')}) side={p.get('side')} len={p.get('length')}")

    print("\n=== items 结构（找 designator 到底在哪一层）===")
    for it in (comps.get("value") or {}).get("items") or []:
        top = it.get("designator")
        props = it.get("props") or {}
        print(f"  type={it.get('componentType'):<10} top.des={top!r:<8} props.Designator={props.get('Designator')!r:<8} "
              f"keys={[k for k in it.keys()][:7]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
