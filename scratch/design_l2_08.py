"""L2_08 五电阻三级分压抽头（three_tap_divider）：8 器件 16 脚 6 网。

拓扑（题面）：
  VIN5V = R1.1
  TAP1  = R1.2, R2.1, R4.1      ← R1/R2 之间抽头，R4 支路也挂这个节点
  TAP2  = R2.2, R3.1, R5.1      ← R2/R3 之间抽头，R5 支路也挂这个节点
  TAP1F = R4.2, C1.1, D1.1      ← R4 后接 C1 滤波 + LED 指示
  TAP2F = R5.2, C2.1            ← R5 后接 C2 滤波
  GND   = R3.2, C1.2, C2.2, D1.2

题目难点（不是电气，是几何）：
  R1~R5 一字排开 x=180/300/420/540/660，间距 120。R 引脚 ±20、本体 ±14，
  相邻器件之间只有 80 空隙，够直连；但 TAP1 的第三脚 R4.1(x=520) 与 R1.2(x=200)
  之间横着 R2、R3 两个本体，TAP2 的 R5.1(x=640) 与 R2.2(x=320) 之间横着 R3、R4。
  直线必然穿本体 → 两条抽头线必须一上一下分别绕开，且不能共用同一条 y（会共线短路）：
    TAP1 走上方 y=520（R2/R3 本体上沿 468，留 52 余量）
    TAP2 走下方 y=400
  TAP1F 与 TAP2F 同理错开：TAP1F 走 y=600（C1.1 正好落在 y=600 上，天然 T 接），
  TAP2F 走 y=560 —— 若 TAP2F 也想走 y=600 就会与 TAP1F 共线重叠，共线拒绝会拦住它。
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
R0603, C100N, LED = "C5879572", "C183163", "C2286"

PLACE = [
    ("R1", R0603, 180, 460, 0),
    ("R2", R0603, 300, 460, 0),
    ("R3", R0603, 420, 460, 0),
    ("R4", R0603, 540, 460, 0),
    ("R5", R0603, 660, 460, 0),
    ("C1", C100N, 780, 620, 0),
    ("C2", C100N, 900, 620, 0),
    ("D1", LED, 1020, 460, 180),
]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    # TAP1：R1.2-R2.1 直连，再把 R4.1 绕上方接进来
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "TAP1"}),
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP1", "via": "wire"}),
    # TAP2：R2.2-R3.1 直连，再把 R5.1 绕下方接进来
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "R3", "b_pin": "1", "net": "TAP2"}),
    ("connect_pins", {"a_designator": "R5", "a_pin": "1", "b_designator": "R3", "b_pin": "1",
                      "net": "TAP2", "via": "wire"}),
    # TAP1F：R4.2 -> C1.1（走 y=600），再把 D1.1 沿同一条干线延伸过去
    ("connect_pins", {"a_designator": "R4", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "TAP1F"}),
    ("connect_pins", {"a_designator": "D1", "a_pin": "1", "b_designator": "C1", "b_pin": "1",
                      "net": "TAP1F", "via": "wire"}),
    # TAP2F：R5.2 -> C2.1（必须错开 y=600，否则与 TAP1F 共线）
    ("connect_pins", {"a_designator": "R5", "a_pin": "2", "b_designator": "C2", "b_pin": "1", "net": "TAP2F"}),
    # 地
    ("attach_port", {"designator": "R3", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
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
                tag = "" if attempt == 1 else f" (重试 {attempt - 1} 次)"
                extra = ""
                if val.get("points"):
                    extra = " path=" + str(val.get("points"))
                elif val.get("at"):
                    extra = f" at={val.get('at')}"
                print(f"step {i:02d} {name:13s} ok=True mode={val.get('mode')}{tag}{extra}")
                break
            print(f"step {i:02d} {name:13s} 第 {attempt} 次失败: "
                  f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:220]}")
            time.sleep(0.6)
        else:
            bad.append((i, name))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_08"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:260])
    print("\nRESULT:", "PASS" if (not fails and not bad) else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if (not fails and not bad) else 1


if __name__ == "__main__":
    raise SystemExit(main())
