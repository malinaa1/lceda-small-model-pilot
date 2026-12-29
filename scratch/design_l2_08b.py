"""L2_08 五电阻三级分压抽头（v2）：支路电容就近挂到自己的电阻上方。

v1 失败（数据驱动定位，不是猜）：
  题面把 C1(780,620)、C2(900,620) 都放在最右侧、引脚朝下。TAP1F 为了从 R4.2(560,460)
  接到 C1.1(780,600)，实际走成 (560,460)->(590,455)->(780,455)->(780,570)->(780,600)，
  相当于沿 x=780 拉了一条 y∈[455,600] 的竖线，把右侧竖直通道整个堵死。
  于是 TAP2F 从 R5.2(680,460) 无论走哪条水平线跨到 x=900，都要穿这条竖线 ——
  三条候选全部回读成 C2.1=TAP1F（被 TAP1F 吞掉），R5.2 悬空。

v2 布局（y 越大越靠上）：
  主干 y=460: R1(160) R2(280) R3(400) R4(540) R5(660) ... D1(1020,rot180)
  上方支路: C1(540,620) 贴在 R4 正上方；C2(660,620) 贴在 R5 正上方
  两条滤波干线各走各的 y，互不侵占：
    TAP1F 走 y=560（C1.1 在 (540,600)，从 (540,560) 竖直接上）
    TAP2F 走 y=520
  两条抽头绕行线一上一下：TAP1 绕 y=520 上方、TAP2 绕 y=400 下方。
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
    ("C1", C100N, 540, 620, 0),
    ("C2", C100N, 660, 620, 0),
    ("D1", LED, 1020, 460, 180),
]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    # TAP1：R1.2-R2.1 直连；R4.1 绕主干上方 y=520 接进来
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "TAP1"}),
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP1", "via": "wire"}),
    # TAP2：R2.2-R3.1 直连；R5.1 绕主干下方 y=400 接进来（与 TAP1 的 y=520 严格分开）
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "R3", "b_pin": "1", "net": "TAP2"}),
    ("connect_pins", {"a_designator": "R5", "a_pin": "1", "b_designator": "R3", "b_pin": "1",
                      "net": "TAP2", "via": "wire"}),
    # TAP1F：R4.2 -> C1.1（就近短接），再把 D1.1 沿同一条 y=560 干线延伸出去
    ("connect_pins", {"a_designator": "R4", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "TAP1F"}),
    ("connect_pins", {"a_designator": "D1", "a_pin": "1", "b_designator": "C1", "b_pin": "1",
                      "net": "TAP1F", "via": "wire"}),
    # TAP2F：R5.2 -> C2.1（走 y=520，不与 TAP1F 的 y=560 冲突）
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
