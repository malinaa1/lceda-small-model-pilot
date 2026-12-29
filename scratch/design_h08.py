"""造新模板 dual_led_555_pot：5V 输入、555 定时、两路 LED（一路闪一路常亮）、电位器调速（holdout H08 目标板）。

电路原理（为什么这么搭）：
    555 接无稳态，只用一个定时电容 CT 和一个电位器当"放电电阻"：
        t_high ≈ 0.693 × (R1 + RV) × CT
        t_low  ≈ 0.693 × RV × CT
    R1=10k、RV=0~100k、CT=10uF → 周期 0.07s（RV=0）到 1.4s（RV=100k），
    转速从"快速闪烁"一直到"慢慢呼吸"，旋钮一拧就变速 —— 这就是题面要的"电位器能调速度"。
    电位器接成变阻器（抽头 2 与 3 短接），只用一个抽头节点，避免三端电位器在原理图上
    多出一根悬空腿；抽头短接到 3 号端，剩下的 1—2 之间才是可变电阻。
    第二路 LED 不接 555，直接从 5V 经 1k 限流常亮 —— 题面要求"一路呼吸一路常亮"，
    常亮那路不该受定时器影响，它是"电源在不在"的指示。
    CONT(5) 挂 100nF 到地：555 内部 2/3VCC 分压点的旁路，不加会抖。

料号（全部 EDA 库实搜，非 C99 伪编号）：
    U1   NE555 定时器              SOP-8                  C504549
    R1   10kΩ 1%                   0603                   C5879572
    RV1  RM065-104 100k 电位器     RES-ADJ-SMD（3 脚）     C5205024   抽头在 2 号脚
    CT1  10uF 16V X7R              0805                   C377778    竖放
    C1   1uF 16V X7R 0603          C2762597（横放）        中频去耦
    C2   100nF 0603                C183163（竖放）         高频去耦
    C3   100nF 0603                C183163（竖放）         CONT 旁路
    R3   1kΩ 1%                    0603                   C269704    呼吸灯限流
    R4   1kΩ 1%                    0603                   C269704    常亮灯限流
    D1   红色 LED 0603             C2286（横放，1=A 在右）
    D2   红色 LED 0603             C2286（横放，1=A 在右）

布线原则（沿用 H05/H07 验证过的两条铁律）：
  1) 电源/地一律用电源符号按名字合并，只有真信号网才拉实线 —— 长干线必压躺平器件的同高引脚。
  2) attach_port 的 offset 只能给正值（<=0 会被硬夹回 40），所以同一列引脚要用不同 offset 错开竖线。
  3) 555 的 TRIG(2) 在左、THRES(6) 在右，同属 TIMING 网 —— 主干从 TRIG 往外绕到芯片下方 y=520 再向右，
     这是 H07 踩通的做法；绕到芯片上方会撞电源符号。

用法：python scratch/design_h08.py [--check]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402
from eval import model_eval as me  # noqa: E402

SID = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else \
    "12abac84-43d0-46ee-a5b9-83e5526955dc"

# des, lcsc, x, y, rotation
PLACE = [
    ("U1", "C504549", 650, 560, 0),    # NE555
    ("R1", "C5879572", 800, 700, 0),   # 10k，VIN5V→DISCH
    ("RV1", "C5205024", 800, 600, 0),  # 100k 电位器，DISCH→TIMING
    ("CT1", "C377778", 800, 450, 0),   # 10uF 定时电容（竖放）
    ("C3", "C183163", 750, 460, 0),    # 100nF CONT 旁路（竖放）
    ("C1", "C2762597", 450, 680, 0),   # 1uF 中频去耦（横放）
    ("C2", "C183163", 650, 700, 0),    # 100nF 高频去耦（竖放）
    ("R3", "C269704", 510, 560, 0),    # 1k 呼吸灯限流
    ("D1", "C2286", 430, 560, 0),      # 呼吸灯
    ("R4", "C269704", 450, 400, 0),    # 1k 常亮灯限流
    ("D2", "C2286", 370, 400, 0),      # 常亮灯
]

STEPS = [
    # ---- 555 供电 / 复位 / 地 ----
    # RESET(4) 与 GND(1) 同在 x=590 这一列、只隔 30，符号竖线都是 40 长必然对不齐 →
    # 只给 RESET 打 VIN5V 符号（往上 80），GND 拉实线接到 C2.1
    ("attach_port", {"designator": "U1", "pin": "4", "net_name": "VIN5V", "style": "power", "offset": 80}),
    ("add_wire", {"net": "GND", "points": [[590, 580], [570, 580], [570, 680], [650, 680]]}),
    ("attach_port", {"designator": "U1", "pin": "8", "net_name": "VIN5V", "style": "power", "offset": 40}),

    # ---- 去耦 ----
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "VIN5V", "style": "power"}),

    # ---- 定时链：VIN5V—R1—DISCH—RV1(变阻)—TIMING—CT1—GND ----
    ("attach_port", {"designator": "R1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    # DISCH：从 DISCH(7) 往外绕到 x=750 下拉，再右转进 R1.1 —— x=750 这条竖线与 C3 本体(y≤474)不相遇
    ("add_wire", {"net": "DISCH", "points": [[700, 570], [750, 570], [750, 700], [780, 700]]}),
    # RV1.1 从 x=750 那条竖线上取点（T 型，同网）
    ("add_wire", {"net": "DISCH", "points": [[750, 590], [780, 590]]}),
    # TIMING 主干：TRIG(2) 往左到 x=540、上到 y=520、再向右横穿到 x=840（从芯片下方走）
    ("add_wire", {"net": "TIMING", "points": [[590, 570], [540, 570], [540, 520], [840, 520]]}),
    ("add_wire", {"net": "TIMING", "points": [[700, 560], [730, 560], [730, 520]]}),
    ("add_wire", {"net": "TIMING", "points": [[820, 590], [840, 590], [840, 520]]}),
    ("add_wire", {"net": "TIMING", "points": [[800, 470], [800, 520]]}),
    # 抽头(2) 短接到 3 号端：电位器当两端可变电阻用
    ("add_wire", {"net": "TIMING", "points": [[800, 605], [800, 630], [840, 630], [840, 590]]}),
    ("attach_port", {"designator": "CT1", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # ---- CONT 旁路：100nF 到地 ----
    # x=770 这条竖线只与 TIMING 主干十字交叉（交叉不连通），不能走 x=730（那里是 THRES 的分支点）
    ("add_wire", {"net": "CONT", "points": [[700, 550], [770, 550], [770, 480], [750, 480]]}),
    ("attach_port", {"designator": "C3", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # ---- 输出级：OUT(3)—R3—D1—GND（呼吸） / VIN5V—R4—D2—GND（常亮） ----
    ("add_wire", {"net": "PWM", "points": [[590, 560], [530, 560]]}),
    ("add_wire", {"net": "LED1_A", "points": [[490, 560], [450, 560]]}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "R4", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("add_wire", {"net": "LED2_A", "points": [[430, 400], [390, 400]]}),
    ("attach_port", {"designator": "D2", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

# 走线前逐条核对引脚真实坐标：导线"创建成功"不代表落在引脚上（H07 v1 就是这么翻的）
PIN_GUARD = {
    ("U1", "4"): (590, 550), ("U1", "3"): (590, 560), ("U1", "2"): (590, 570), ("U1", "1"): (590, 580),
    ("U1", "8"): (700, 580), ("U1", "7"): (700, 570), ("U1", "6"): (700, 560), ("U1", "5"): (700, 550),
    ("R1", "1"): (780, 700), ("R1", "2"): (820, 700),
    ("RV1", "1"): (780, 590), ("RV1", "2"): (800, 605), ("RV1", "3"): (820, 590),
    ("CT1", "1"): (800, 430), ("CT1", "2"): (800, 470),
    ("C3", "1"): (750, 440), ("C3", "2"): (750, 480),
    ("C1", "1"): (430, 680), ("C1", "2"): (470, 680),
    ("C2", "1"): (650, 680), ("C2", "2"): (650, 720),
    ("R3", "1"): (490, 560), ("R3", "2"): (530, 560),
    ("D1", "1"): (450, 560), ("D1", "2"): (410, 560),
    ("R4", "1"): (430, 400), ("R4", "2"): (470, 400),
    ("D2", "1"): (390, 400), ("D2", "2"): (350, 400),
}

EXPECT = {
    "VIN5V": ["C1.2", "C2.2", "R1.2", "R4.2", "U1.4", "U1.8"],
    "GND": ["C1.1", "C2.1", "C3.1", "CT1.1", "D1.2", "D2.2", "U1.1"],
    "DISCH": ["R1.1", "RV1.1", "U1.7"],
    "TIMING": ["CT1.2", "RV1.2", "RV1.3", "U1.2", "U1.6"],
    "CONT": ["C3.2", "U1.5"],
    "PWM": ["R3.2", "U1.3"],
    "LED1_A": ["D1.1", "R3.1"],
    "LED2_A": ["D2.1", "R4.1"],
}


def verify(bad=None) -> int:
    nets = me._netlist_pins(SID)
    by_net: dict[str, list[str]] = {}
    for pin, net in nets.items():
        by_net.setdefault(net, []).append(pin)
    got = {k: sorted(v) for k, v in by_net.items() if k and k != "None"}
    print("\n网表:", json.dumps(got, ensure_ascii=False, sort_keys=True))
    print("期望:", json.dumps(EXPECT, ensure_ascii=False, sort_keys=True))
    ok_nets = got == EXPECT
    print("\n网表比对:", "PASS" if ok_nets else "FAIL")
    if not ok_nets:
        for k in sorted(set(got) | set(EXPECT)):
            if got.get(k) != EXPECT.get(k):
                print(f"  差异 {k}: got={got.get(k)} want={EXPECT.get(k)}")
    return 0 if (ok_nets and not bad) else 1


def main() -> int:
    if "--check" in sys.argv:
        return verify()
    op = executor.execute_action("open_schematic", {}, SID)
    print("打开原理图:", op.get("ok"), str(op.get("error") or "")[:120])
    if not op.get("ok"):
        return 1
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} {lcsc:11s} ok={r.get('ok')} {str(r.get('error') or '')[:70]}")

    drift = []
    for (des, pin), want in PIN_GUARD.items():
        r = executor._pin_xy(SID, des, pin)
        v = r.get("value") if r.get("ok") else None
        if not v:
            drift.append((des, pin, "查不到"))
        elif (v["x"], v["y"]) != want:
            drift.append((des, pin, f'{v["x"]},{v["y"]} != {want[0]},{want[1]}'))
    print("引脚守卫:", "全部一致" if not drift else f"{len(drift)} 处不一致")
    for d in drift:
        print("  ", d)
    if drift:
        print("坐标已漂移，停手待重探。")
        return 2

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        print(f"step {i:02d} {name:13s} {args.get('designator','')}.{args.get('pin','')} "
              f"ok={r.get('ok')} {str(r.get('error') or '')[:100]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))
    return verify(bad)


if __name__ == "__main__":
    raise SystemExit(main())
