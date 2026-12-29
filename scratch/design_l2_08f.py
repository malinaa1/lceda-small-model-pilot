"""L2_08 五电阻三级分压抽头（v6）：TAP1F 三点共线，用一次 add_wire 画成一笔。

v5 已经电学 PASS（12 步全 ok、6 网 16 脚、断言 7/7），但排版 score 86 / verdict FAIL：
  diagonal_wire=1  → 定位到 (560,460)->(680,270) 一段斜线
  duplicate_label  → TAP1F/TAP1/TAP2 各 2 个标签

斜线根因（probe_wire_line.py 拿到的原始数据，不是推测）：
  TAP1F 被合并成一根 9 顶点 Wire，
  line=[680,300, 680,270, 590,270, 590,460, 560,460, 680,270, 830,270, 830,300, 860,300]
  其中 (560,460) 后面直接是 (680,270) —— 拐点 (590,460) 被吃掉。
  原因：step06 与 step07 两条 connect_pins 的终点都落在 C1.1 引脚点 (680,300)，
  EDA 合并同网络 Wire 时重排顶点，跨图元共点导致硬拐点退化成斜跳线。
  与 L2_07 v3 的 connect_bus 事故同一机理。

v6 破法：R4.2(560,460)、C1.1(680,300)、D1.1(855,300) 本来就排成一条直角折线
  (560,460)->(590,460)->(590,300)->(855,300)，且 (590,300)->(855,300) 天然压过 C1.1(680,300)。
  改成一次 add_wire 画完整条干线：单次 create 内部不会有跨图元合并，拐点不会被吃。
  画完再做一次网表回读，确认 R4.2/C1.1/D1.1 三点都进了 TAP1F。

其余 11 步沿用 v5（已全部实测 ok）。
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
    ("R1", R0603, 160, 460, 0),
    ("R2", R0603, 280, 460, 0),
    ("R3", R0603, 400, 460, 0),
    ("R4", R0603, 540, 460, 0),
    ("R5", R0603, 660, 460, 0),
    ("C1", C100N, 680, 320, 0),
    ("C2", C100N, 660, 600, 0),
    ("D1", LED, 880, 300, 180),
]

# TAP1F 一笔干线：R4.2 -> 拐点 -> 压过 C1.1 -> D1.1
TAP1F_POINTS = [[560, 460], [590, 460], [590, 300], [860, 300]]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "TAP1"}),
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP1", "via": "wire"}),
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "R3", "b_pin": "1", "net": "TAP2"}),
    ("connect_pins", {"a_designator": "R5", "a_pin": "1", "b_designator": "R3", "b_pin": "1",
                      "net": "TAP2", "via": "wire"}),
    # TAP2F：R5.2(680,460) 右侧出线 x=710，上到 y=580 进 C2.1(660,580)
    ("connect_pins", {"a_designator": "R5", "a_pin": "2", "b_designator": "C2", "b_pin": "1", "net": "TAP2F"}),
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
                print(f"step {i:02d} {name:13s} ok=True{tag}{extra}")
                break
            print(f"step {i:02d} {name:13s} 第 {attempt} 次失败: "
                  f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:220]}")
            time.sleep(0.6)
        else:
            bad.append((i, name))

    # ---- TAP1F 一笔干线（替代原来两次 connect_pins，消除跨图元共点）----
    print("\n[TAP1F] 一笔 add_wire:", TAP1F_POINTS)
    w = executor._add_wire(SID, TAP1F_POINTS, "TAP1F")
    print("[TAP1F] add_wire ok=", w.get("ok"), json.dumps(w.get("error") or "", ensure_ascii=False)[:200])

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
