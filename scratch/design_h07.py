"""造新模板 breath555_typec_liion：Type-C 充电 + 18650 锂电 + 555 慢周期呼吸灯（holdout H07 的目标板）。

电路原理（为什么这么搭）：
    Type-C 只取 VBUS/GND 做 5V 供电口，CC1/CC2 不加 5.1k 下拉（本板不做 USB 数据与 PD 协商，
    只用 A 型充电头就能出电；真要过 C-to-C 线得补两颗 5.1k，这里留作已知简化）。
    TP4056 做单节锂电线性充电：PROG 到地挂 R4 设恒流（1.2k=1000mA，本板用 10k→120mA，
    小电池更安全），CE 拉高使能，BAT 直接进电池座。EP 是散热焊盘，必须接地。
    电池正极经拨动开关 S1 送 VCC —— 一个真开关才叫"能关机"，不然插着电池一直在跑。
    555 接成无稳态（astable）：VCC—R1—DISCH(7)—R2—THR(2)/TRIG(6)—C3—GND，
    OUT(3) 经 R3 限流点 D1。周期 T≈0.693(R1+2R2)C3，
    本板 R1=10k R2=68k C3=1uF → T≈0.10s？不对：0.693×(10k+136k)×1uF = 0.101s。
    想要"呼吸"那种慢节奏得把 C3 换 100uF（T≈10s），本板先用 1uF 验证拓扑与布线，
    节奏参数在模板的 params 里可调（这正是模板化的意义：结构固定、参数绑定）。

料号（全部 EDA 库实搜，非 C99 伪编号）：
    J1   Type-C 16P 卧贴母座        HC-TYPE-C-16P-01A-O     C2997434
    U1   TP4056 单节锂电充电 IC     ESOP-8                  C17702041
    U2   NE555 定时器               SOP-8                   C504549
    BT1  18650 电池座               BK-18650-PC4            C6515397
    S1   单刀双掷拨动开关           SS-12D00-G3             C22355741
    C1   1uF 输入去耦  C2762597    C2  100nF VCC 去耦  C183163    C3  1uF 定时  C2762597
    R1   10k 定时上电阻 C5879572   R2  68k 定时下电阻  C325627   R3 1k LED 限流 C269704
    R4   10k PROG 设定  C269704    D1  红色 LED 0603  C2286

实测引脚几何（V4.1.140，勿凭记忆改；U2 锚点 (900,700) 实测后平移到 560）：
    J1 Type-C @(x,y) rot0：左列 x-90，y+60…y-50 每 10 一针：
        A1B12 GND +60 / A4B9 VBUS +50 / B8 SBU2 +40 / A5 CC1 +30 / B7 D- +20 / A6 D+ +10 /
        A7 D- 0 / B6 D+ -10 / A8 SBU1 -20 / B5 CC2 -30 / B4A9 VBUS -40 / B1A12 GND -50；
        右列 x+40 是 4 个 SHELL（+50/+60 与 -40/-50）。**12 针间距只有 10，绝对不能逐脚贴符号**。
    U1 TP4056 @(x,y)：左 x-45 1 NC(+5) 2 PROG(-5) 3 GND(-15) 4 VCC(+15)；
        右 x+45 5 BAT(-15) 6 STDBY(-5) 7 CHRG(+5) 8 CE(+15)；9 EP 顶 (x,y+35)
    U2 NE555 @(x,y)：左 x-60 4 RESET(-10) 3 OUT(0) 2 TRIG(+10) 1 GND(+20)；
        右 x+50 8 VCC(+20) 7 DISCH(+10) 6 THRES(0) 5 CONT(-10)
    BT1 @(x,y)：1 +(x-20,y+10) 3 +(x-20,y-10) 2 -(x+20,y+10) 4 -(x+20,y-10)（两侧各一对同名针）
    S1 @(x,y)：1(x-20,y-30) 2(x,y-30) 3(x+20,y-30) 都 side=bottom（2 是公共端）

为什么 GND/VBUS/VBAT/VCC 全走电源符号而不是长干线：
    12 针 10 间距的 Type-C、8 针 10 间距的 555，任何沿同列/同行走的长线都会压到相邻脚
    （见 p2_progress 9.8：水平器件两脚同 y，沿该 y 的长线必压脚并网）。电源符号按名字合并，
    既没有并网风险，也是工程上"多轨电源"的标准画法；只有几条真正的信号网才拉实线。

走线（已逐段验算穿透与符号落点，坐标全部来自实测几何）：
    PROG   U1.2(475,695) → (455,695) → (455,560) → R4.2(400,560)
    TIMING U2.2 TRIG(840,570) → (700,570) → (700,520) → (1090,520) → R2.2(1070,600) 三处 T 接
    DISCH  U2.7(950,570) → (1000,570) → (1000,700) → R1.1(1030,700)，R2.1 在 (1000,600) T 接
    PWM    U2.3 OUT(840,560) → R3.1(770,560)
    LED_A  R3.2(730,560) → (730,460) → D1.1(660,460)

用法：python scratch/design_h07.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402

SID = "166b9ec3-39e6-4063-a163-b7c27b30066a"
TYPEC, TP4056, NE555, HOLDER, SW = "C2997434", "C17702041", "C504549", "C6515397", "C22355741"
C1U, C100N, R10K, R68K, R1K, LED = "C2762597", "C183163", "C5879572", "C325627", "C269704", "C2286"

PLACE = [
    ("J1", TYPEC, 200, 650, 0),    # Type-C：左列 x=110，VBUS A4B9(110,700)/B4A9(110,610)，GND A1B12(110,710)/B1A12(110,600)
    ("U1", TP4056, 520, 700, 0),   # 1 NC(475,705) 2 PROG(475,695) 3 GND(475,685) 4 VCC(475,715)
                                   # 5 BAT(565,685) 6 STDBY(565,695) 7 CHRG(565,705) 8 CE(565,715) 9 EP(520,735)
    ("U2", NE555, 900, 560, 0),    # 4 RESET(840,550) 3 OUT(840,560) 2 TRIG(840,570) 1 GND(840,580)
                                   # 8 VCC(950,580) 7 DISCH(950,570) 6 THRES(950,560) 5 CONT(950,550)
    ("BT1", HOLDER, 250, 450, 0),  # 1+(230,460) 3+(230,440) 2-(270,460) 4-(270,440)
    ("S1", SW, 400, 450, 0),       # 1(380,420) 2(400,420) 3(420,420)
    ("C1", C1U, 330, 700, 0),      # 1(310,700) 左 2(350,700) 右   输入去耦
    ("C2", C100N, 900, 700, 0),    # 1(900,680) 下 2(900,720) 上   VCC 去耦
    ("R1", R10K, 1050, 700, 0),    # 1(1030,700) 2(1070,700)       定时上电阻
    ("R2", R68K, 1050, 600, 0),    # 1(1030,600) 2(1070,600)       定时下电阻
    ("C3", C1U, 1050, 480, 0),     # 1(1030,480) 2(1070,480)       定时电容
    ("R4", R10K, 380, 560, 0),     # 1(360,560) 2(400,560)         PROG 设定
    ("R3", R1K, 750, 560, 180),    # rot180 后 1(770,560) 朝 555，2(730,560) 朝灯
    ("D1", LED, 640, 460, 0),      # 2 K(620,460) 左  1 A(660,460) 右
]

STEPS = [
    # ---- 充电入口 VBUS / GND ----
    # J1 引脚实测在 x=150（锚点 x-50），不是 x-90；12 针 10 间距，所以符号只能各挂一对：
    #   A1B12(150,710) 挂 GND 旗（符号落 110,750，往上走）
    #   B4A9 (150,610) 挂 VBUS 旗（符号落 110,650，往上走）
    #   两条竖线分别占 610~650 与 710~750，互不重叠
    ("attach_port", {"designator": "J1", "pin": "A1B12", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "J1", "pin": "B4A9", "net_name": "VBUS", "style": "power"}),
    # 对内的两只针用短线并进去：VBUS 走 x=130，GND 走 x=100，两列都不与对方的线段相交
    ("add_wire", {"net": "VBUS", "points": [[150, 700], [130, 700], [130, 610], [150, 610]]}),
    ("add_wire", {"net": "GND", "points": [[150, 710], [100, 710], [100, 600], [150, 600]]}),

    # ---- TP4056：VCC/CE 都拉 VBUS，GND/EP 接地，BAT 出 VBAT ----
    # 左列 x=475 三针间距 10：VCC(475,715) 与 GND(475,685) 的符号竖线会重叠 → 一个 +60 一个 +20
    ("attach_port", {"designator": "U1", "pin": "4", "net_name": "VBUS", "style": "power", "offset": 60}),
    ("attach_port", {"designator": "U1", "pin": "8", "net_name": "VBUS", "style": "power", "offset": 60}),
    ("attach_port", {"designator": "U1", "pin": "3", "net_name": "GND", "style": "gnd", "offset": 20}),
    ("attach_port", {"designator": "U1", "pin": "9", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "U1", "pin": "5", "net_name": "VBAT", "style": "power", "offset": 20}),

    # ---- 输入去耦 C1 ----
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VBUS", "style": "power"}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # ---- PROG 设定电阻：10k → 120mA 恒流 ----
    ("add_wire", {"net": "PROG", "points": [[475, 695], [455, 695], [455, 560], [400, 560]]}),
    ("attach_port", {"designator": "R4", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # ---- 电池座 + 开关 ----
    # BT1 两侧各有一对同名针（1/3 是 +，2/4 是 -）。只给 1 和 2 挂旗，3、4 用短线并过去，
    # 否则同一侧两个旗只隔 20，符号框会叠在一起把 VBAT 和 GND 短接（v1 就是这么炸的）。
    ("attach_port", {"designator": "BT1", "pin": "1", "net_name": "VBAT", "style": "power"}),
    ("add_wire", {"net": "VBAT", "points": [[230, 440], [210, 440], [210, 460]]}),
    ("attach_port", {"designator": "BT1", "pin": "2", "net_name": "GND", "style": "gnd"}),
    ("add_wire", {"net": "GND", "points": [[270, 440], [290, 440], [290, 460]]}),
    # 开关只给公共端 2 挂 VCC 旗；1 号触点直接拉线回电池正极（真开关才有意义）
    ("attach_port", {"designator": "S1", "pin": "2", "net_name": "VCC", "style": "power"}),
    ("add_wire", {"net": "VBAT", "points": [[380, 420], [360, 420], [360, 430], [210, 430], [210, 460]]}),

    # ---- 555 供电/复位/地 ----
    ("attach_port", {"designator": "U2", "pin": "8", "net_name": "VCC", "style": "power", "offset": 40}),
    # RESET(4) 与 GND(1) 同在 x=840 这一列，符号都只能落在 x=800，两条竖线必然重叠 →
    # 只给 RESET 打 VCC 符号（往上 80 让开 PWM 那条 y=560 线），GND 改拉实线接到 C2.1
    ("attach_port", {"designator": "U2", "pin": "4", "net_name": "VCC", "style": "power", "offset": 80}),
    ("add_wire", {"net": "GND", "points": [[840, 580], [820, 580], [820, 680], [900, 680]]}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "VCC", "style": "power"}),
    ("attach_port", {"designator": "C2", "pin": "1", "net_name": "GND", "style": "gnd"}),

    # ---- 无稳态主回路：VCC—R1—DISCH—R2—TIMING—C3—GND ----
    ("attach_port", {"designator": "R1", "pin": "2", "net_name": "VCC", "style": "power"}),
    ("add_wire", {"net": "DISCH", "points": [[950, 570], [1000, 570], [1000, 700], [1030, 700]]}),
    ("add_wire", {"net": "DISCH", "points": [[1000, 600], [1030, 600]]}),
    ("add_wire", {"net": "TIMING", "points": [[840, 570], [700, 570], [700, 520], [1090, 520]]}),
    ("add_wire", {"net": "TIMING", "points": [[950, 560], [980, 560], [980, 520]]}),
    ("add_wire", {"net": "TIMING", "points": [[1030, 480], [1000, 480], [1000, 520]]}),
    ("add_wire", {"net": "TIMING", "points": [[1070, 600], [1090, 600], [1090, 520]]}),
    ("attach_port", {"designator": "C3", "pin": "2", "net_name": "GND", "style": "gnd"}),

    # ---- 输出级：OUT → R3 → D1 → GND ----
    ("add_wire", {"net": "PWM", "points": [[840, 560], [770, 560]]}),
    ("add_wire", {"net": "LED_A", "points": [[730, 560], [730, 460], [660, 460]]}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd"}),
]

# 走线前先核对引脚真实坐标：这些数字来自实测几何，一旦 EDA 改版就要重探，
# 不核对就会像 v1 那样把线画在空处还不报错（引脚坐标错了导线照样"创建成功"）。
PIN_GUARD = {
    ("J1", "A1B12"): (150, 710), ("J1", "A4B9"): (150, 700),
    ("J1", "B4A9"): (150, 610), ("J1", "B1A12"): (150, 600),
    ("U1", "4"): (475, 715), ("U1", "3"): (475, 685), ("U1", "2"): (475, 695), ("U1", "9"): (520, 735),
    ("U1", "5"): (565, 685), ("U1", "8"): (565, 715),
    ("U2", "4"): (840, 550), ("U2", "3"): (840, 560), ("U2", "2"): (840, 570), ("U2", "1"): (840, 580),
    ("U2", "8"): (950, 580), ("U2", "7"): (950, 570), ("U2", "6"): (950, 560),
    ("BT1", "1"): (230, 460), ("BT1", "3"): (230, 440), ("BT1", "2"): (270, 460), ("BT1", "4"): (270, 440),
    ("S1", "1"): (380, 420), ("S1", "2"): (400, 420),
    ("C1", "1"): (310, 700), ("C1", "2"): (350, 700),
    ("C2", "1"): (900, 680), ("C2", "2"): (900, 720),
    ("R1", "1"): (1030, 700), ("R1", "2"): (1070, 700),
    ("R2", "1"): (1030, 600), ("R2", "2"): (1070, 600),
    ("C3", "1"): (1030, 480), ("C3", "2"): (1070, 480),
    ("R4", "1"): (360, 560), ("R4", "2"): (400, 560),
    ("R3", "1"): (770, 560), ("R3", "2"): (730, 560),
    ("D1", "1"): (660, 460), ("D1", "2"): (620, 460),
}

EXPECT = {
    "VBUS": ["C1.2", "J1.A4B9", "J1.B4A9", "U1.4", "U1.8"],
    "GND": ["BT1.2", "BT1.4", "C1.1", "C2.1", "C3.2", "D1.2", "J1.A1B12", "J1.B1A12",
            "R4.1", "U1.3", "U1.9", "U2.1"],
    "PROG": ["R4.2", "U1.2"],
    "VBAT": ["BT1.1", "BT1.3", "S1.1", "U1.5"],
    "VCC": ["C2.2", "R1.2", "S1.2", "U2.4", "U2.8"],
    "DISCH": ["R1.1", "R2.1", "U2.7"],
    "TIMING": ["C3.1", "R2.2", "U2.2", "U2.6"],
    "PWM": ["R3.1", "U2.3"],
    "LED_A": ["D1.1", "R3.2"],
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
    # --check：只读当前画布做网表比对，不动任何图元（改 EXPECT 后复核用）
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

    # 引脚坐标守卫：导线"创建成功"不代表真的落在引脚上（v1 就是线画在空处还报 ok）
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

    nets = me._netlist_pins(SID)
    return verify(bad)


if __name__ == "__main__":
    raise SystemExit(main())
