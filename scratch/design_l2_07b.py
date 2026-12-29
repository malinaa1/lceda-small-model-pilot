"""L2_07 反接保护（v2）：D1/D2 竖直堆叠 —— 反接保护的标准画法。

v1 失败根因（实测数据，不是猜）：
  D1.2 引出末端 (275,460)、D2.1 的 GND 引出末端 (295,460)，同处 y=460 且只隔 20 单位，
  嘉立创把这段自动接成一条线 (275,460)->(295,460) net=GND，
  于是整条 VCLAMP 绕行线被改名成 GND（DRC: ONENETNAME "VCLAMP、VCLAMP、GND"）。
  结论：不同网络的水平引出线不能在同一条 y 上"相对"着，间隔再大也不稳。

v2 布局（世界坐标）：
  D1(220,460)  D2(220,600)   ← 竖直堆叠，右端竖一根 VCLAMP 干线 x=275
  D3(500,460)  R1(640,460)  R2(780,460)  R3(920,460)  C1(1050,460)
  C2(620,620)
  左端：D1.1 -> VIN5V 符号（上），D2.1 -> GND 符号（下，off=-40 再拉开 60）
  这就是真实原理图里反接保护二极管的画法：两个管子反向并联，共用左右两个节点。
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
DIODE, R0603, C100N = "C129869", "C5879572", "C183163"

PLACE = [
    ("D1", DIODE, 220, 460, 0),
    ("D2", DIODE, 220, 600, 0),
    ("D3", DIODE, 500, 460, 0),
    ("R1", R0603, 640, 460, 0),
    ("R2", R0603, 780, 460, 0),
    ("R3", R0603, 920, 460, 0),
    ("C1", C100N, 1050, 460, 0),
    ("C2", C100N, 620, 620, 0),
]

STEPS = [
    ("attach_port", {"designator": "D1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "D2", "pin": "1", "net_name": "GND", "style": "gnd", "offset": -40}),
    ("connect_pins", {"a_designator": "D1", "a_pin": "2", "b_designator": "D2", "b_pin": "2", "net": "VCLAMP"}),
    ("label_pin", {"designator": "D3", "pin": "1", "net_name": "VCLAMP", "lead": 30, "offset": 0}),
    ("connect_pins", {"a_designator": "D3", "a_pin": "2", "b_designator": "R1", "b_pin": "1", "net": "VPROT"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "NODE_A"}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "R3", "pin": "1", "net_name": "NODE_A", "lead": 30, "offset": 0}),
    ("connect_pins", {"a_designator": "R3", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "FILT"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "C2", "pin": "1", "net_name": "VPROT", "lead": 30, "offset": 0}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

RETRY = 3


def main() -> int:
    cleared = clear_schematic(SID)
    print("清板:", json.dumps(cleared, ensure_ascii=False))
    if not cleared.get("confirmed"):
        print("清板未确认干净，中止")
        return 2

    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {json.dumps(r.get('error') or '', ensure_ascii=False)[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        for attempt in range(1, RETRY + 1):
            r = executor.execute_action(name, args, SID)
            val = r.get("value") if isinstance(r.get("value"), dict) else {}
            if r.get("ok"):
                tag = "" if attempt == 1 else f" (重试 {attempt - 1} 次成功)"
                pts = val.get("points")
                print(f"step {i:02d} {name:13s} ok=True mode={val.get('mode')}{tag}"
                      f"{(' path=' + str(pts)) if pts else ''}")
                break
            print(f"step {i:02d} {name:13s} 第 {attempt} 次失败: "
                  f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:150]}")
            time.sleep(0.6)
        else:
            bad.append((i, name))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_07"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:240])
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
