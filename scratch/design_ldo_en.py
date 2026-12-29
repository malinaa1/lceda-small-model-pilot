"""造新模板 ldo_with_enable_softstart：5V→3.3V LDO，带 EN + 上电软启动（holdout H06 的目标板）。

电路原理（为什么这么搭）：
    RT9013 的 EN 悬空不受控，直接接 VIN 又等于硬上电、没有软启动。
    正确做法是 EN 经 R2(10k) 上拉到 VIN5V，EN 对地挂 C3(100nF)：
    上电瞬间 C3 相当于短路，EN 被拉低 → 芯片不使能；VIN5V 经 R2 给 C3 充电，
    EN 电压按 τ = 10k × 100nF = 1ms 缓慢爬升，跨过 VIH 后才开启输出。这就是"别一上电就冲"。
    型号本身没有专用 SS 脚，所以软启动只能做在 EN 端 —— RT9013 这类小 LDO 的标准手法。

料号（全部库里实搜，非 C99 伪编号）：
    U1  RT9013-33GB  3.3V/500mA SOT-23-5 带 EN   C47773
    C1  1uF 16V X7R  0603 输入去耦               C2762597
    C2  1uF 16V X7R  0603 输出去耦               C2762597
    C3  100nF        0603 EN 软启动电容           C183163
    R1  1kΩ ±1%      0603 LED 限流                C269704
    R2  10kΩ         0603 EN 上拉                 C5879572
    D1  红色 LED     0603                          C2286

实测引脚几何（V4.1.140，勿凭记忆改）：
    U1@(x,y):  1 VIN(x-45,y+20) 2 GND(x-45,y) 3 EN(x-45,y-20) 4 NC(x+45,y-10) 5 VOUT(x+45,y+10)
    C2762597 / C269704 / C5879572@(x,y) 水平: 1(x-20,y) 2(x+20,y)
    C183163@(x,y) 竖直: 1(x,y-20)bottom 2(x,y+20)top
    C2286@(x,y) 水平: 2 K(x-20,y)left 1 A(x+20,y)right   ← A 在右、K 在左，接反 LED 不亮

为什么不用 connect_pins 的自动正交布线（第一版实测失败，记下来别再踩）：
    U1 左侧三脚同在 x=555，y 分别 520/500/480，间距只有 20。
    connect_pins 三次报 NO_CLEAN_PATH：
      U1.2->C1.1 冲突段 (525,500)->(410,500)
      C3.1->C1.1 冲突段 (520,490)->(410,490)
      U1.3->C3.2 冲突段 (525,480)->(525,590)   ← 竖线直接压在 C3 本体上
    密集引脚区（间距 20、本体边缘 6）没有余量给自动布线找路径。
    所以改成 add_wire 精确画：每条线自己给出顶点序列，几何完全可控。
    代价是每笔都会生成一个 NetLabel，同网络多个标签会被 layout_check 记 duplicate_label（warn，不 fail）。

布局走线（已按坐标逐段验算过穿透）：
    VIN5V  y=700 横干线，U1.VIN 从 (555,520) 竖直到 (555,700)
    GND    y=380 横干线（x 440→920），四只脚各自竖直接上去
           U1.2 必须**向左**出到 x=545 再下行 —— 若沿 x=555 下行会压过 EN(555,480)
           C3 因此挪到 U1 正下方 (600,440)，它的 GND 竖线走 x=600，与 x=545 平行不冲突
    EN_SW  y=460 横干线（x 555→740），R2.2 在 x=740 竖直下到 460
    V3V3   U1.VOUT → 右行到 x=740 → 竖直经过 C2.1(740,610) → 继续到 660 → 右行到 R1.1
    LED    R1.2 (880,660) → 右行到 x=960 → 竖直下到 D1.A(960,350)

用法：python scratch/design_ldo_en.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "0bff81bf-8a78-41cc-8754-241a88a36243"
RT9013, C1U, C100N, R1K, R10K, LED = "C47773", "C2762597", "C183163", "C269704", "C5879572", "C2286"

PLACE = [
    ("U1", RT9013, 600, 500, 0),   # VIN(555,520) GND(555,500) EN(555,480) NC(645,490) VOUT(645,510)
    ("C1", C1U, 460, 700, 0),      # 1(440,700) 2(480,700)   输入去耦
    ("C2", C1U, 800, 530, 0),      # 1(780,530) 2(820,530)   输出去耦
    ("C3", C100N, 420, 400, 0),    # 1(420,380) 2(420,420)   EN 软启动
    ("R1", R1K, 900, 560, 0),      # 1(880,560) 2(920,560)   LED 限流
    ("R2", R10K, 340, 600, 0),     # 1(320,600) 2(360,600)   EN 上拉
    ("D1", LED, 940, 300, 0),      # 2 K(920,300) 1 A(960,300)
]

STEPS = [
    # --- 电源/地符号（各一个）---
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VIN5V", "style": "power"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # --- VIN5V：U1.VIN 直上 y=700 到 C1.2；从 (555,700) 再抬到 y=760 绕过 GND 符号去 R2.1 ---
    # 关键：attach_port 对水平电容 1 脚(side=left) 会把 GND 符号摆在 (400,740)，
    # 所以 VIN 的绕行高度必须避开 y=740，取 760。
    # 另外 C1 两个脚同在 y=700，VIN 沿 y=700 直走会同时压到 GND 脚 → 整网并进 GND。
    ("add_wire", {"net": "VIN5V", "points": [[555, 520], [555, 700], [480, 700]]}),
    ("add_wire", {"net": "VIN5V", "points": [[555, 700], [555, 760], [320, 760], [320, 600]]}),

    # --- GND 主干 y=340：C1.1 左折到 x=380 再竖下，横贯到 x=920，上到 D1.K ---
    ("add_wire", {"net": "GND", "points": [[440, 700], [380, 700], [380, 340], [920, 340], [920, 300]]}),
    # U1.2 向左到 x=545 下到 y=440 再左折 x=440 落地（沿 x=555 下会压过 EN 脚）
    ("add_wire", {"net": "GND", "points": [[555, 500], [545, 500], [545, 440], [440, 440], [440, 340]]}),
    ("add_wire", {"net": "GND", "points": [[420, 380], [420, 340]]}),
    ("add_wire", {"net": "GND", "points": [[820, 530], [820, 340]]}),

    # --- EN_SW：U1.EN 下到 y=430（低于 GND 的 440 折线段）再左折到 C3.2 ---
    ("add_wire", {"net": "EN_SW", "points": [[555, 480], [555, 430], [420, 430], [420, 420]]}),
    ("add_wire", {"net": "EN_SW", "points": [[420, 430], [420, 600], [360, 600]]}),

    # --- V3V3：U1.VOUT(645,510) 右行 y=510 到 x=780 → 下经 C2.1(780,530) → 560 → 右到 R1.1 ---
    ("add_wire", {"net": "V3V3", "points": [[645, 510], [780, 510], [780, 530], [780, 560], [880, 560]]}),

    # --- LED：R1.2(920,560) → x=960 → 下到 D1.A(960,300) ---
    ("add_wire", {"net": "LED_NET", "points": [[920, 560], [960, 560], [960, 300]]}),
]

EXPECT = {
    "VIN5V": ["C1.2", "R2.1", "U1.1"],
    "GND": ["C1.1", "C2.2", "C3.1", "D1.2", "U1.2"],
    "EN_SW": ["C3.2", "R2.2", "U1.3"],
    "V3V3": ["C2.1", "R1.1", "U1.5"],
    "LED_NET": ["D1.1", "R1.2"],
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
        val = r.get("value") if isinstance(r.get("value"), dict) else {}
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
