"""L2_08 五电阻三级分压抽头（v5）：滤波支路压到主干下方，TAP1F 收成一条水平干线。

四版实测数据链（全部来自回读/冲突报错，没有一条是推测）：
  v1  C1(780,620)/C2(900,620) 右侧朝下 → TAP1F 沿 x=780 拉 y∈[455,600] 长竖线，
      堵死右侧通道，TAP2F 三条候选全回读成 C2.1=TAP1F。
  v2  C1/C2 就近挂 R4/R5 上方(540,620)/(660,620) → TAP2 绕行走 y=520 跨 x[350,610]，
      挡住 R4→C1 竖直通道，step06 NO_CLEAN_PATH。
  v3  C1/C2 抬高(780,560)/(900,480) → TAP1F 为接 D1.1 又走成 (780,425)->(780,510)，
      x=780 再被占，step08 NO_CLEAN_PATH。
  v4  绕行线本想全压下方(400/300)，但实测 TAP2 落到 y=550（y=400 被 TAP1 占、
      y=520 被拒，候选退到 +90 档）→ 跨 x[350,610]，x=590 在其内，
      而 R4.2 的 lead 正是 x=590，R4 向上的竖直通道被夹死。

根因（geometry.py:98 path_candidates）：候选只有三级——引脚朝向正交 / 中点±60 / 两点外±90。
  只要滤波支路的竖直引线 x 落在抽头绕行线的横向跨度内，就一定无路可走。

v5 破法：把滤波支路整体压到主干**下方**，与两条绕行线分层。
  实测 TAP1 绕行 y=400 跨 x[230,490]；x=590 在其右界之外 → (590,460)->(590,300) 竖线安全。
  TAP1F 因此收成一条水平干线 y=300：R4.2 → C1.1(680,300) → D1.1(855,300)，三点同线，最规整。
  TAP2F 仍在上方 x[660,710]，与 TAP2 绕行右界 610 相隔 50。

布局（y 越大越靠上）：
  主干  y=460: R1(160) R2(280) R3(400) R4(540) R5(660)
  绕行  y=400: TAP1  (R4.1 520 -> R2.1 260)
  绕行  y=550: TAP2  (R5.1 640 -> R3.1 380)
  TAP1F 干线 y=300: C1(680,320)  D1(880,300,rot180)
  TAP2F 支路 y=580: C2(660,600)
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

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "TAP1"}),
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP1", "via": "wire"}),
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "R3", "b_pin": "1", "net": "TAP2"}),
    ("connect_pins", {"a_designator": "R5", "a_pin": "1", "b_designator": "R3", "b_pin": "1",
                      "net": "TAP2", "via": "wire"}),
    # TAP1F：R4.2(560,460) 经 (590,460) 竖直下到 y=300，再水平进 C1.1(680,300)
    ("connect_pins", {"a_designator": "R4", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "TAP1F"}),
    # TAP1F：D1.1(855,300) 沿同一条 y=300 干线接到 C1.1，三点共线
    ("connect_pins", {"a_designator": "D1", "a_pin": "1", "b_designator": "C1", "b_pin": "1",
                      "net": "TAP1F", "via": "wire"}),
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
