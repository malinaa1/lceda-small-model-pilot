"""造新模板 dual_channel_adc_front：双通道 5V→1.65V 分压采样前端，各自带 RC（holdout H05 的目标板）。

电路原理（为什么这么搭）：
    单片机 ADC 一般 3.3V 参考，直接量 5V 会打满甚至伤脚。标准做法是电阻分压到 1/2 Vref 附近，
    再在抽头对地并一颗小电容，把采样瞬间的电荷冲击吸收掉（否则 ADC 采样保持电容充电会让读数跳）。
    两个通道完全独立、参数一致，才叫"双通道前端"——不是一路分压复用，那样两路会互相串扰。

    R1:R2 = 20k:10k → 分压比 10/(20+10) = 1/3 → 5V × 1/3 = 1.667V
    （名义要 1.65V，误差 +1.0%，是 E24 取整的工程正确取舍；要更准得用 1% 组合或精密分压器）

料号（全部 EDA 库实搜，非 C99 伪编号）：
    R1/R3  20kΩ ±1% 0603  RMC060320K1%N   C269707   上分压
    R2/R4  10kΩ     0603  RMC060310K        C5879572  下分压
    C1/C2  100nF    0603                    C183163   采样滤波（竖直符号）

实测引脚几何（V4.1.140，勿凭记忆改）：
    R 水平 @(x,y): 1(x-20,y)left 2(x+20,y)right，本体 x±14 / y±8
    C183163 竖直 @(x,y): 1(x,y-20)bottom 2(x,y+20)top，本体 x±8 / y±14

为什么不用 Y 形长干线（第一版思路已否决）：
    两个通道放在同一 y 上拉一条 VIN5V 长横线，会正好压过 R1.1/R3.1 这两只躺平的同高引脚
    （水平器件两脚同 y，任何沿该 y 走的长线都必压脚 → 整网并网，见 p2_progress 9.8）。
    所以改用「每个器件旁各贴一个电源/地符号」的工程标准画法，彻底没有长干线，也就没有并网风险。

走线（已逐段验算穿透与符号落点）：
    通道 1  ADC1: R1.2(320,650) → (320,610) → (280,610) → R2.1(280,530)
             C1.2(420,610) → (320,610) 落在上面那笔的顶点上（T 型，按官方要求分两次 create）
    通道 2  ADC2: 平移 +350，几何完全同构
    GND 一律 attach_port：R2.2/R4.2 走 side=right，C1.1/C2.1 走 side=bottom，
    符号落点 (360,570)/(710,570)/(460,530)/(810,530) 互不重叠，也不在任何走线上。

用法：python scratch/design_dual_adc.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "82159a20-5eab-4b80-bb3d-67c586d0d60b"
R20K, R10K, C100N = "C269707", "C5879572", "C183163"

PLACE = [
    # 通道 1
    ("R1", R20K, 300, 650, 0),   # 1(280,650) 2(320,650)  上分压
    ("R2", R10K, 300, 530, 0),   # 1(280,530) 2(320,530)  下分压
    ("C1", C100N, 420, 590, 0),  # 1(420,570) 2(420,610)  采样滤波
    # 通道 2（平移 +350）
    ("R3", R20K, 650, 650, 0),   # 1(630,650) 2(670,650)
    ("R4", R10K, 650, 530, 0),   # 1(630,530) 2(670,530)
    ("C2", C100N, 770, 590, 0),  # 1(770,570) 2(770,610)
]

STEPS = [
    # --- 电源/地符号：每个器件旁各一个，避免长干线并网 ---
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "R3", "pin": "1", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "R2", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "R4", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C2", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # --- ADC1 抽头：R1.2 → R2.1，C1.2 在 (320,610) 处 T 型并入 ---
    ("add_wire", {"net": "ADC1", "points": [[320, 650], [320, 610], [280, 610], [280, 530]]}),
    ("add_wire", {"net": "ADC1", "points": [[420, 610], [320, 610]]}),

    # --- ADC2 抽头：同构，+350 ---
    ("add_wire", {"net": "ADC2", "points": [[670, 650], [670, 610], [630, 610], [630, 530]]}),
    ("add_wire", {"net": "ADC2", "points": [[770, 610], [670, 610]]}),
]

EXPECT = {
    "VIN5V": ["R1.1", "R3.1"],
    "GND": ["C1.1", "C2.1", "R2.2", "R4.2"],
    "ADC1": ["C1.2", "R1.2", "R2.1"],
    "ADC2": ["C2.2", "R3.2", "R4.1"],
}


def main() -> int:
    op = executor.execute_action("open_schematic", {}, SID)
    print("打开原理图:", op.get("ok"), str(op.get("error") or "")[:120])
    if not op.get("ok"):
        return 1
    print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
    for des, lcsc, x, y, rot in PLACE:
        r = executor.execute_action(
            "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
        )
        print(f"place {des:3s} {lcsc} ok={r.get('ok')} {str(r.get('error') or '')[:70]}")

    bad = []
    for i, (name, args) in enumerate(STEPS, 1):
        r = executor.execute_action(name, args, SID)
        print(f"step {i:02d} {name:13s} ok={r.get('ok')} {str(r.get('error') or '')[:100]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))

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


if __name__ == "__main__":
    raise SystemExit(main())
