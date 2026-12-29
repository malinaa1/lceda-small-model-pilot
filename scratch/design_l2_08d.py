"""L2_08 五电阻三级分压抽头（v4）：抽头绕行线全走主干下方，滤波支路全走上主上方。

三版失败的数据链（全部是实测回读，不是推测）：
  v1  C1(780,620)/C2(900,620) 右侧朝下。TAP1F 实际走 (560,460)->(590,455)->(780,455)
      ->(780,570)->(780,600)，沿 x=780 拉出 y∈[455,600] 长竖线，堵死右侧竖直通道；
      TAP2F 三条候选全部回读成 C2.1=TAP1F，R5.2 悬空。
  v2  C1/C2 就近挂到 R4/R5 上方(540,620)/(660,620)。TAP2 的绕行线（R5.1(640)↔R3.1(400)）
      实测走 y=520 跨 x 350~610，正好挡在 R4→C1 的竖直通道上，step06 NO_CLEAN_PATH。
  v3  C1/C2 抬高到(780,560)/(900,480) 走水平短接。TAP1F 为把 D1.1(995,460) 接到 C1.1，
      又走成 (590,425)->(780,425)->(780,510) ，x=780 再次被占，TAP2F NO_CLEAN_PATH。

根因（读 geometry.py:98 path_candidates 得到）：候选只有「引脚朝向正交 / 中点±60 / 两点外±90」
三级，绕不开"滤波竖直引线与抽头水平绕行线在 x 上重叠"这种冲突。

v4 解法（结构性，不是调坐标）：
  抽头绕行线全部压到主干**下方**（y<460）：TAP1 走 y=400、TAP2 走 y=300，两者 gap=100；
  滤波支路全部放到主干**上方**（y>460）：C1(540,700)、C2(660,600)。
  竖直引线只在 y∈[460,700] 区间活动，永远碰不到 y=400/300 的绕行线。
  同时 C1/C2 分别正对 R4/R5，两条滤波干线各自就近，不再跨过对方。

布局（y 越大越靠上）：
  主干 y=460:  R1(160) R2(280) R3(400) R4(540) R5(660) ...... D1(1020,rot180)
  下方 y=400:  TAP1 绕行 (R4.1 520 -> R2.1 260)
  下方 y=300:  TAP2 绕行 (R5.1 640 -> R3.1 380)
  上方 y=700:  C1(540)      y=600: C2(660)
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
    ("C1", C100N, 540, 700, 0),
    ("C2", C100N, 660, 600, 0),
    ("D1", LED, 1020, 460, 180),
]

STEPS = [
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    # --- TAP1：R1.2-R2.1 直连（间隙直连），R4.1 压到主干下方 y=400 绕回来
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "TAP1"}),
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R2", "b_pin": "1",
                      "net": "TAP1", "via": "wire"}),
    # --- TAP2：R2.2-R3.1 直连，R5.1 压到更下方 y=300 绕回来（与 TAP1 的 y=400 隔 100）
    ("connect_pins", {"a_designator": "R2", "a_pin": "2", "b_designator": "R3", "b_pin": "1", "net": "TAP2"}),
    ("connect_pins", {"a_designator": "R5", "a_pin": "1", "b_designator": "R3", "b_pin": "1",
                      "net": "TAP2", "via": "wire"}),
    # --- TAP1F：R4.2 竖直上到 C1.1（C1 正对 R4），再把 D1.1 沿 y=650 接进同一条干线
    ("connect_pins", {"a_designator": "R4", "a_pin": "2", "b_designator": "C1", "b_pin": "1", "net": "TAP1F"}),
    ("connect_pins", {"a_designator": "D1", "a_pin": "1", "b_designator": "C1", "b_pin": "1",
                      "net": "TAP1F", "via": "wire"}),
    # --- TAP2F：R5.2 竖直上到 C2.1（C2 正对 R5），全程 x 在 660~710，远离 TAP1F 的 540~590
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
