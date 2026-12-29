"""探 H09（锂电 + 3.3V + 过放保护）需要的新器件真实引脚几何。

必探的四个：
  U3  LM393  SOP-8 双比较器  C504553   —— 8 个脚的编号/左右排布，决定哪个是 IN+/IN-/OUT
  U4  TL431  SOT-23-3 可调基准 C2887585 —— 1/2/3 谁是 REF、谁是 CATHODE、谁是 ANODE
  R  47k     0603            C375512   —— 分压下臂（决定过放阈值 3.03V）
  R  2.4k    0603            C25993    —— TP4056 PROG（决定充电电流 500mA）

为什么必须实探：`lib_Device.getByLcscIds` 的 pinNames 恒空；datasheet 的封装引脚序
与 EDA 符号库不保证一致（H07 的 Type-C 左列 x-50 就被我按 x-90 记错过）。
LM393 尤其坑：贴片 SOP-8 的 1 脚位置与符号旋转方向直接决定 IN+/IN- 会不会接反——
接反的后果不是报错，是"电量高时反而断电"，属于能通过网表检查但电路全错的静默错误。

用法：python scratch/probe_h09.py <sid>
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 else "919af797-259b-4d5a-94b2-218b6ebdb446"

PARTS = [
    ("C504553", "U3", 320, 560),    # LM393 SOP-8
    ("C2887585", "U4", 620, 560),   # TL431 SOT-23-3
    ("C375512", "R3", 820, 640),    # 47k 0603（分压下臂）
    ("C25993", "R9", 820, 520),     # 2.4k 0603（PROG）
    ("C116674", "R4", 820, 420),    # 100k 0603（迟滞 + 上拉）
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
