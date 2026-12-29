"""L2_06 两级稳压 5V->3.3V->2.5V（工程化实现 v2）。

题面给的坐标保持不变，但改变了密集引脚的引出方式：
  AMS1117 的 1/2/3 脚在同一侧、间距只有 10，题面原稿让 VIN5V 与 V3V3 都从左侧
  引到同一 x 通道，实测 VIN5V 的 L 形引线占住了 U1.2 的引出点 (300,460)，
  随后 V3V3 从同一点起步就被并网（V3V3 消失、U1.2 归 VIN5V）。
  工程做法：让每个脚的引出竖线各占一条独立 x 通道，互不穿插。

  U1 左侧：VIN5V(pin3) x=300 向上至 410 / V3V3(pin2) x=270 向下至 500 / GND(pin1) x=240
  U2 左侧：V3V3(pin3) x=650 向上至 410 / V2V5(pin2) x=630 向下至 490 / GND(pin1) x=660 向下至 510

实体布线只保留两处必须的：U1.4(Vout tab, 右) -> C2.1(下)、R1.2 -> D1.1。
其余网络（VIN5V / V3V3 / V2V5）按真实原理图习惯用网络标签铺开，GND 走地符号。
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
AMS, C100N, R10K, LED = "C5205141", "C183163", "C5879572", "C2286"

PLACE = [
    ("C1", C100N, 180, 460, 0),
    ("U1", AMS, 400, 460, 0),
    ("C2", C100N, 560, 460, 0),
    ("U2", AMS, 760, 460, 0),
    ("C3", C100N, 920, 460, 0),
    ("C4", C100N, 180, 620, 0),
    ("R1", R10K, 560, 620, 0),
    ("D1", LED, 920, 620, 180),
]

STEPS = [
    # --- 输入级 VIN5V ---
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("label_pin", {"designator": "U1", "pin": "3", "net_name": "VIN5V", "lead": 40, "offset": -40}),
    ("connect_pins", {"a_designator": "C1", "a_pin": "2", "b_designator": "U1", "b_pin": "3", "net": "VIN5V"}),
    # --- U1 周围 ---
    ("label_pin", {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 100, "offset": 0}),
    ("label_pin", {"designator": "U1", "pin": "2", "net_name": "V3V3", "lead": 70, "offset": 40}),
    ("connect_pins", {"a_designator": "U1", "a_pin": "4", "b_designator": "C2", "b_pin": "1", "net": "V3V3"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    # --- U2 周围 ---
    ("label_pin", {"designator": "U2", "pin": "3", "net_name": "V3V3", "lead": 50, "offset": -40}),
    ("attach_port", {"designator": "U2", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "U2", "pin": "2", "net_name": "V2V5", "lead": 70, "offset": 30}),
    ("label_pin", {"designator": "U2", "pin": "4", "net_name": "V2V5", "lead": 40, "offset": -40}),
    # --- 输出级 2.5V 负载 ---
    ("attach_port", {"designator": "C3", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "C3", "pin": "1", "net_name": "V2V5", "lead": 30, "offset": 0}),
    ("attach_port", {"designator": "C4", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("label_pin", {"designator": "C4", "pin": "1", "net_name": "V2V5", "lead": 30, "offset": 0}),
    ("label_pin", {"designator": "R1", "pin": "1", "net_name": "V2V5", "lead": 30, "offset": 0}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "D1", "b_pin": "1", "net": "LED_25"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]


def main() -> int:
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} ok={r.get('ok')} {json.dumps(r.get('error') or '', ensure_ascii=False)[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        val = r.get("value") if isinstance(r.get("value"), dict) else {}
        print(f"step {i:02d} {name:13s} ok={r.get('ok')} mode={val.get('mode')} "
              f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:130]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    tasks = json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
    task = next(t for t in tasks if t["id"].startswith("L2_06"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:260])
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
