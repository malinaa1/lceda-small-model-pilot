"""L2_10 完整小模块：3.3V 稳压 + 分压采样 + 双指示 + 钳位保护（11 器件 / 6 网）。

题面网络：
  VIN5V  = {C1.2, U1.3}                       2 脚
  V3V3   = {U1.2, U1.4, C2.1, C3.1, R1.1, R3.1}  6 脚
  VADC   = {R1.2, R2.1, R4.1}                 3 脚
  LED_33 = {R3.2, D1.1}                       2 脚
  CLAMP  = {R4.2, D2.1}                       2 脚
  GND    = {C1.1, U1.1, C2.2, C3.2, R2.2, D1.2, D2.2}  7 脚

设计依据（承接 §10.7 沉淀规则 + L2_06 的 AMS1117 密集引脚事故）：
  1. V3V3 有 6 脚且横向天然铺开（U1 在 380、R3 在 940，跨度 620 > long_span 500）。
     → 近端（U1.4 / C2.1 / C3.1 / R1.1）走实体线；远端（U1.2、R3.1）用 label_pin 隔空，
       这类"同名网络标签"连接是原理图标准画法，且不进 net_span。
  2. AMS1117 引脚间距只有 10（1/2/3 都在左侧 x=320，y=470/460/450），
     L2_06 实测过：正对引脚摆电源符号会短路。→ U1.1/U1.2/U1.3 全部用 label_pin + lead 引出，
     三条引出线分别落在 x=220 / x=280 / x=270，且 offset 各不同，避免标签互压。
  3. VADC 的第三脚 R4.1 用 T 接（R1.2→R2.1 干线中点 (760,460) 竖直下到 R4.1），
     接入点是干线**中点**而不是引脚点 —— L2_08 实测端点共点才会触发顶点重排。
  4. GND 7 脚全部独立地符号，不做汇聚。

布局（y 越大越靠上；R 本体 x±14，引脚 x±20；C 引脚 y±20；D 引脚 x±20）：
  主行 y=460: C1(160) U1(380) C2(540) R1(680) R2(820) R3(940) D1(1060,rot180)
  支路 y=340: R4(760) D2(880,rot180)
  上方 y=620: C3(460)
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
R0603, C100N, LED, DIODE, AMS = "C5879572", "C183163", "C2286", "C129869", "C5205141"

PLACE = [
    ("C1", C100N, 160, 460, 0),
    ("U1", AMS, 380, 460, 0),
    ("C2", C100N, 540, 460, 0),
    ("C3", C100N, 400, 620, 0),
    ("R1", R0603, 680, 460, 0),
    ("R2", R0603, 820, 460, 0),
    # LED 链独立一层 y=620，远离主行 y=460 的一切 GND 引线与标签
    ("R3", R0603, 820, 620, 0),
    ("D1", LED, 940, 620, 180),
    # R4 上移到 y=340 做 VADC 的钳位分压；D2 用 rot=0（1 脚朝左正对 R4.2，
    # 2 脚朝右接地），避免 rot180 时 GND 引线从左端回折、压到 CLAMP 线上。
    ("R4", R0603, 780, 340, 0),
    ("D2", DIODE, 920, 340, 0),
]

# (动作名, 参数)  —— 实体线先建，T 接与标签后建
STEPS = [
    # --- VIN5V：C1.2 电源符号；U1.3 拉长到 x=220 打标签（不与任何 GND 引线同列）
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("label_pin", {"designator": "U1", "pin": "3", "net_name": "VIN5V", "lead": 100}),
    # --- GND：C1.1 地符号
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    # --- V3V3 近端实体链：U1.4 -> C2.1 -> R1.1
    ("connect_pins", {"a_designator": "U1", "a_pin": "4", "b_designator": "C2", "b_pin": "1", "net": "V3V3"}),
    ("connect_pins", {"a_designator": "C2", "a_pin": "1", "b_designator": "R1", "b_pin": "1", "net": "V3V3"}),
    # --- V3V3：C3.1 用 add_wire 显式画路径。不能用 connect_pins ——
    #     实测 ortho_path 会沿目标引脚 x=540 列竖直下探，必穿过 C2.2(540,480) 的 GND 引脚点，
    #     整片 V3V3 被并成 GND。这里手绘：x=400 列下行 -> y=410 横穿 -> 只在 y410-440 进 x=540，
    #     全程避开 C2.2 所在 y∈[480,520]。
    ("add_wire", {"points": [[400, 600], [400, 560], [400, 410], [540, 410], [540, 440]],
                  "net": "V3V3"}),
    # --- V3V3 远端两脚打标签：U1.2 走 x=260 列、R3.1 走 (760,620)，都不与 GND 同点
    ("label_pin", {"designator": "U1", "pin": "2", "net_name": "V3V3", "lead": 60, "offset": 40}),
    ("label_pin", {"designator": "R3", "pin": "1", "net_name": "V3V3", "lead": 40}),
    # --- VADC：R1.2 -> R2.1 干线；R4.1 从干线中点 (750,460) 竖直下接
    ("connect_pins", {"a_designator": "R1", "a_pin": "2", "b_designator": "R2", "b_pin": "1", "net": "VADC"}),
    ("connect_pins", {"a_designator": "R4", "a_pin": "1", "b_designator": "R1", "b_pin": "2",
                      "net": "VADC", "via": "wire"}),
    # --- LED_33：R3.2 -> D1.1（D 引脚间距 ±25，D1@940 的 1 脚在 915）
    ("connect_pins", {"a_designator": "R3", "a_pin": "2", "b_designator": "D1", "b_pin": "1", "net": "LED_33"}),
    # --- CLAMP：R4.2(800,340) -> D2.1(895,340)，D2 rot0 让 1 脚朝左正对
    ("connect_pins", {"a_designator": "R4", "a_pin": "2", "b_designator": "D2", "b_pin": "1", "net": "CLAMP"}),
    # --- 其余 GND：C2.2 向上、C3.2 向上、D2.2 向右，各在独立 x 列
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C3", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "D2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    # --- U1.1 GND 拉长到 x=280 / y=590 打标签，与 U1.2 的 x=260 列完全错开
    ("label_pin", {"designator": "U1", "pin": "1", "net_name": "GND", "lead": 40, "offset": 120}),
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
                  f"{json.dumps(r.get('error') or '', ensure_ascii=False)[:240]}")
            time.sleep(0.6)
        else:
            bad.append((i, name))

    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    print("\n网表:", json.dumps({k: sorted(v) for k, v in sorted(by_net.items())}, ensure_ascii=False))

    task = next(t for t in json.load(open(ROOT / "eval" / "l2_tasks.json", encoding="utf-8"))
                if t["id"].startswith("L2_10"))
    res = me.evaluate_assertions(SID, task["assertions"])
    fails = [r for r in res if not r.get("passed")]
    for r in res:
        print(("PASS " if r.get("passed") else "FAIL "), r.get("type"),
              "" if r.get("passed") else json.dumps(r.get("detail"), ensure_ascii=False)[:300])
    good = not fails and not bad
    print("\nRESULT:", "PASS" if good else f"FAIL ({len(fails)} assertions, {len(bad)} actions)")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
