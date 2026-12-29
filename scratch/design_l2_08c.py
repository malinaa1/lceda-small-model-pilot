"""L2_08 五电阻三级分压抽头（v3）：C1/C2 抬高到主干附近，滤波干线走水平短接。

v1 失败：C1(780,620)/C2(900,620) 都在最右侧、引脚朝下。TAP1F 为把 R4.2(560,460) 接到
  C1.1(780,600)，实际走 (560,460)->(590,455)->(780,455)->(780,570)->(780,600)，
  沿 x=780 拉了 y∈[455,600] 的竖线，把右侧竖直通道堵死；TAP2F 三条候选全部回读成
  C2.1=TAP1F，R5.2 悬空。

v2 失败：把 C1/C2 就近挂到 R4/R5 正上方(540,620)/(660,620)，结果 TAP2 的绕行线
  （R5.1(640)↔R3.1(400)，实测走 y=520，跨 x 350~610）正好挡在 R4→C1 的竖直通道上，
  step06 R4.2->C1.1 报 NO_CLEAN_PATH。→ C1/C2 不能落在抽头绕行线的横向跨度内。

v3 布局：
  主干 y=460: R1(160) R2(280) R3(400) R4(540) R5(660) ... D1(1020,rot180)
  两条抽头绕行线都在 x<660 的左侧区域（TAP1 走 y=400 下方、TAP2 走 y=520 上方），
  不碰右侧的 C1(780,560)/C2(900,480)。
  C1/C2 抬高到主干附近，滤波干线变成水平短接，不再产生长竖线：
    TAP1F 主干走 y=540（C1.1 正好在 (780,540)，天然 T 接点）
    TAP2F 走 y=460（C2.1 在 (900,460)，与 D1 之间还留 70 的 gap）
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
    ("C1", C100N, 780, 560, 0),
    ("C2", C100N, 900, 480, 0),
    ("D1", LED, 1020, 460, 180),
]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "TAP1"}),
    # TAP1 第三脚：R4.1(520) 向左绕到 R2.1(260)，跨度 x<520，不碰 C1(780)/C2(900)
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP1", "via": "wire"}),
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "R3", "b_pin": "1", "net": "TAP2"}),
    # TAP2 第三脚：R5.1(640) 向左绕到 R3.1(380)，跨度 x<640，也不碰右侧
    ("connect_pins", {"a_designator": "R5", "a_pin": "1", "b_designator": "R3", "b_pin": "1",
                      "net": "TAP2", "via": "wire"}),
    # TAP1F：R4.2(560,460) -> C1.1(780,540)，水平短接（不再有长竖线）
    ("connect_pins", {"a_designator": "R4", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "TAP1F"}),
    # TAP1F：D1.1(995,460) 沿 y=540 接到 C1.1
    ("connect_pins", {"a_designator": "D1", "a_pin": "1", "b_designator": "C1", "b_pin": "1",
                      "net": "TAP1F", "via": "wire"}),
    # TAP2F：R5.2(680,460) -> C2.1(900,460)，几乎直线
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
