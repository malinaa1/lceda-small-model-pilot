"""造新模板 liion_charger_3v3_guard：锂电充电 + 3.3V LDO + 电量指示 + 过放保护（holdout H09 目标板）。

这是目前最复杂的一块（23 器件 / 12 网 / 59 脚），复杂度来自"一个板子同时有四件事"：

    ① 充电管理   J1(Type-C) → TP4056 → 18650；PROG 定 500mA（R=2.4k，I=1200/R）
    ② 3.3V 输出  电池 → S1 开关 → RT9013-33 → V3V3
    ③ 电量指示   绿灯 = 3.3V 正常；红灯 = 电池低于门限（拉到 VBAT 侧，低电时亮）
    ④ 过放保护   TL431 出 2.5V 基准，LM393 比较"电池分压 vs 基准"，
                 电池掉到 3.03V 以下就把 RT9013 的 EN 拉低 → 关输出，红灯亮
                 （100k 回授做迟滞，避免在门限上反复开关）

为什么这一版比 H07/H08 难，难在哪：
    a) LM393 的脚序陷阱：左列 y 顺序是 1(+30)/3(-10)/2(0)/4(-20)，**不是按编号排**。
       把 IN+ 与 IN- 接反不会报错，只会表现为"电量高时反而断电"。
    b) TL431 的 REF 与 CATHODE 只隔 10 单位，又必须短接成 2.5V 基准 → 需要小 U 形走线。
    c) 过放门限全落在电阻比值上：2.5V × (10k+47k)/47k = **3.03V** 截止；
       迟滞由 100k 从输出回授到分压中点，约 ±30mV。
    d) 三个 LED 极性各不同：绿灯接 V3V3→地；红灯接 VBATS→LBO（低电平点亮）；
       充电灯接 VBUS→CHRG（TP4056 开漏灌电流）。接反只是"不亮"，网表查不出来。

料号（全部 EDA 库实搜 + 实放探脚，非 C99 伪编号）：
    J1  Type-C 16P 卧贴  C2997434      左列 x-50
    U1  TP4056 ESOP-8    C17702041
    BT1 18650 电池座     C6515397
    S1  SS-12D00-G3      C22355741     2 为公共端（脚在 y-30）
    U2  RT9013-33GB      C47773        SOT-23-5
    U3  LM393 SOP-8      C504553      只用第一路
    U4  TL431 SOT-23-3   C2887585     1 REF / 2 CATHODE / 3 ANODE
    R1 10k C5879572  R2 10k C5879572  R3 47k C375512  R4 100k C116674
    R5 100k C116674  R6 1k C269704   R7 1k C269704   R8 1k C269704  R9 2.4k C25993
    C1 1uF C2762597  C2 1uF C2762597  C3 1uF C2762597  C4 100nF C183163
    D1/D2/D3 红色或绿色 LED 0603  C2286

设计上刻意做的两件事（不是随手搭）：
    · 上拉与基准都取自 **VBATS**（电池侧），不取 V3V3 —— 否则一旦关断输出，
      比较器自己也断电，保护会锁死在关断态，插上充电器也回不来。
    · 基准用 TL431 而不是"直接从 3V3 分压"：3V3 是受保护对象，拿它当基准等于拿被测量当尺子。

本轮踩到并已修正的坑（第一版整板短成 GND）：
    **同一列相邻脚（间距 < 40）不能都打 attach_port**。符号竖线从引脚起沿 offset 方向延伸，
    40 长与 80 长的两条竖线在间距 30 的相邻脚上必然重叠 → 两个网直接短路。
    所以一列只留一个符号，其余电源脚用短实线牵到旁边再打符号。
    另：`connect_pins` 在这个板上两次翻车（一次穿芯片本体 NO_CLEAN_PATH，
    一次 READBACK_MISMATCH 把 VBAT 画成 GND）—— 密集/跨簇一律改手画折线。

用法：
    python scratch/design_h09.py                     # 清板 → 布局 → 守卫 → 布线
    python scratch/design_h09.py --place-only         # 只布局
    python scratch/design_h09.py --no-clear --from 30 # 断点续跑
    python scratch/design_h09.py --check               # 只读复核网表
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.l2_offline_drive import clear_schematic  # noqa: E402
from eval import model_eval as me  # noqa: E402

SID = "89b7ac2e-f7b3-4092-9f04-1882cb3c8cda"  # 2026-12-30 00:59 重启后的新会话（旧 919af797 引脚 API 已崩）

TYPEC = "C2997434"
TP4056 = "C17702041"
BAT_H = "C6515397"
SW = "C22355741"
RT9013 = "C47773"
LM393 = "C504553"
TL431 = "C2887585"
R10K = "C5879572"
R47K = "C375512"
R100K = "C116674"
R1K = "C269704"
R2K4 = "C25993"
C1U = "C2762597"
C100N = "C183163"
LED = "C2286"

# des, lcsc, x, y, rotation
PLACE = [
    ("J1", TYPEC, 170, 610, 0),     # 右列还有壳脚 1(210,560) 2(210,570) 3(210,660)
    ("C1", C1U, 240, 700, 0),       # 从 660 下移到 700：原来 C1.1 的 GND 横线正好插进 J1.3
    ("U1", TP4056, 420, 620, 0),
    ("R9", R2K4, 320, 520, 0),      # 1(300,520) 2(340,520)
    ("BT1", BAT_H, 430, 470, 0),
    ("S1", SW, 600, 470, 0),        # 1(580,440) 2(600,440) 3(620,440)
    ("D3", LED, 490, 730, 0),
    ("R8", R1K, 560, 730, 0),
    ("U4", TL431, 800, 700, 0),
    ("R1", R10K, 700, 700, 0),      # 1(680,700) 2(720,700)  TL431 偏置
    ("U3", LM393, 800, 540, 0),
    ("R2", R10K, 1000, 660, 0),     # 1(980,660) 2(1020,660)
    ("R3", R47K, 940, 560, 0),      # 1(920,560) 2(960,560)
    ("R4", R100K, 880, 470, 0),
    ("R5", R100K, 680, 340, 0),     # 1(660,340)=LBO 2(700,340)=VBATS
    ("R6", R1K, 560, 400, 0),       # 1(540,400)=VBATS 2(580,400)
    ("D2", LED, 620, 400, 180),     # 转 180° → 1=A(600,400) 2=K(640,400)
    ("U2", RT9013, 1060, 560, 0),
    ("C2", C1U, 980, 700, 0),       # 1(960,700) 2(1000,700)  ← 原 1010：C2.2 的 VBATS 引线
                                    # 会横穿 C3.1(1060,700) 的 GND 引脚，把 VBATS 整簇并进 GND
    ("C3", C1U, 1080, 700, 0),      # 从 640 下移到 700：原 GND 竖线 x=1020 压到 TAP
    ("C4", C100N, 1040, 450, 0),    # 竖放 1(1040,430) 2(1040,470)
    ("R7", R1K, 940, 320, 180),     # 转 180° → 1(960,320) 2(920,320)
    ("D1", LED, 860, 320, 0),
]

PIN_GUARD = {
    ("J1", "A1B12"): (120, 670), ("J1", "A4B9"): (120, 660),
    ("J1", "B4A9"): (120, 570), ("J1", "B1A12"): (120, 560),
    # 右侧三个壳脚：Type-C 的金属壳，规范做法是直接下地（或经 1M+1nF）
    ("J1", "1"): (210, 560), ("J1", "2"): (210, 570), ("J1", "3"): (210, 660),
    ("C1", "1"): (220, 700), ("C1", "2"): (260, 700),
    ("U1", "2"): (375, 615), ("U1", "3"): (375, 605), ("U1", "4"): (375, 635),
    ("U1", "5"): (465, 605), ("U1", "7"): (465, 625), ("U1", "8"): (465, 635),
    ("U1", "9"): (420, 655),
    ("R9", "1"): (300, 520), ("R9", "2"): (340, 520),
    ("BT1", "1"): (410, 480), ("BT1", "3"): (410, 460),
    ("BT1", "2"): (450, 480), ("BT1", "4"): (450, 460),
    ("S1", "1"): (580, 440), ("S1", "2"): (600, 440),
    ("D3", "1"): (510, 730), ("D3", "2"): (470, 730),
    ("R8", "1"): (540, 730), ("R8", "2"): (580, 730),
    ("U4", "1"): (745, 705), ("U4", "2"): (745, 695), ("U4", "3"): (855, 700),
    ("R1", "1"): (680, 700), ("R1", "2"): (720, 700),
    ("U3", "1"): (760, 570), ("U3", "2"): (760, 540), ("U3", "3"): (760, 530),
    ("U3", "4"): (760, 520), ("U3", "8"): (840, 570),
    ("R2", "1"): (980, 660), ("R2", "2"): (1020, 660),
    ("R3", "1"): (920, 560), ("R3", "2"): (960, 560),
    ("R4", "1"): (860, 470), ("R4", "2"): (900, 470),
    ("R5", "1"): (660, 340), ("R5", "2"): (700, 340),
    ("R6", "1"): (540, 400), ("R6", "2"): (580, 400),
    ("D2", "1"): (600, 400), ("D2", "2"): (640, 400),
    ("U2", "1"): (1015, 580), ("U2", "2"): (1015, 560), ("U2", "3"): (1015, 540),
    ("U2", "5"): (1105, 570),
    ("C2", "1"): (960, 700), ("C2", "2"): (1000, 700),
    ("C3", "1"): (1060, 700), ("C3", "2"): (1100, 700),
    ("C4", "1"): (1040, 430), ("C4", "2"): (1040, 470),
    ("D1", "1"): (880, 320), ("D1", "2"): (840, 320),
    ("R7", "1"): (960, 320), ("R7", "2"): (920, 320),
}

STEPS = [
    # ============ A. Type-C 的两组电源脚：一条跑道串起来，端头各打一个符号 ============
    # 左列 12 脚挤在 110 单位内，逐脚打符号必然互相压住。GND 跑道 x=80、VBUS 跑道 x=95，平行不相交。
    ("add_wire", {"net": "GND", "points": [[120, 670], [80, 670], [80, 560], [120, 560]]}),
    ("add_wire", {"net": "VBUS", "points": [[120, 660], [95, 660], [95, 570], [120, 570]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 80, "y": 670}),
    ("add_power_port", {"net_name": "VBUS", "style": "power", "x": 95, "y": 570}),
    # Type-C 的金属壳（右侧 1/2/3 三脚）规范做法直接下地，否则悬空会攒静电
    ("add_wire", {"net": "GND", "points": [[210, 560], [210, 660]]}),
    ("add_wire", {"net": "GND", "points": [[210, 660], [210, 690]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 210, "y": 690}),

    # ============ B. TP4056：左列只给 VCC 打符号，GND 拉实线；右列只给 CE 打符号 ============
    ("attach_port", {"designator": "U1", "pin": "4", "net_name": "VBUS", "style": "power", "offset": 40}),
    ("add_wire", {"net": "GND", "points": [[375, 605], [352, 605], [352, 585]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 352, "y": 585}),
    ("attach_port", {"designator": "U1", "pin": "8", "net_name": "VBUS", "style": "power", "offset": 40}),
    ("attach_port", {"designator": "U1", "pin": "9", "net_name": "GND", "style": "gnd", "offset": 40}),
    ("add_wire", {"net": "VBAT", "points": [[465, 605], [490, 605], [490, 575]]}),
    ("add_power_port", {"net_name": "VBAT", "style": "power", "x": 490, "y": 575}),
    # 充电灯：先从 7 脚横着让开 8 脚那一列，再上到 D3 的 K（直上会穿过 CE 的脚）
    ("add_wire", {"net": "CHRG", "points": [[465, 625], [475, 625], [475, 700], [470, 700], [470, 730]]}),
    ("add_wire", {"net": "LEDC_A", "points": [[510, 730], [540, 730]]}),
    ("attach_port", {"designator": "R8", "pin": "2", "net_name": "VBUS", "style": "power", "offset": 40}),
    ("attach_port", {"designator": "C1", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C1", "pin": "2", "net_name": "VBUS", "style": "power"}),
    # PROG：先往右让开 3 脚这一列（GND），再下到 R9.1
    ("add_wire", {"net": "PROG", "points": [[375, 615], [366, 615], [366, 560], [300, 560], [300, 520]]}),
    ("add_wire", {"net": "GND", "points": [[340, 520], [340, 480]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 340, "y": 480}),

    # ============ C. 电池与开关 ============
    ("add_wire", {"net": "VBAT", "points": [[410, 480], [410, 460]]}),
    ("add_wire", {"net": "VBAT", "points": [[410, 480], [410, 510], [580, 510], [580, 440]]}),
    ("add_wire", {"net": "GND", "points": [[450, 480], [450, 460]]}),
    ("add_wire", {"net": "GND", "points": [[450, 480], [450, 500]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 450, "y": 500}),
    # S1 公共端往下出 VBATS（往上会扎进开关本体）
    ("add_wire", {"net": "VBATS", "points": [[600, 440], [600, 415]]}),
    ("add_power_port", {"net_name": "VBATS", "style": "power", "x": 600, "y": 415}),

    # ============ D. 2.5V 基准：TL431 ============
    # REF 与 CATHODE 同侧只隔 10，小 U 形短接成 2.5V 输出
    ("add_wire", {"net": "VREF", "points": [[745, 705], [725, 705], [725, 695], [745, 695]]}),
    # 3 脚 ANODE 直接下地（原来 x=895 的竖线会压在 C2 本体上）
    ("add_wire", {"net": "GND", "points": [[855, 700], [855, 730]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 855, "y": 730}),
    ("attach_port", {"designator": "R1", "pin": "1", "net_name": "VBATS", "style": "power", "offset": 40}),
    # R1 从 VBATS 偏置进 REF，走 y=720 从 431 上方绕过本体
    ("add_wire", {"net": "VREF", "points": [[720, 700], [720, 720], [745, 720], [745, 705]]}),
    # 基准送进比较器 IN1-(2)：从 U 形左腿下到 y=660，再横过去（x=712 避开 C2 与 TAP）
    ("add_wire", {"net": "VREF", "points": [[760, 540], [712, 540], [712, 660], [725, 660], [725, 695]]}),

    # ============ E. 分压 + 迟滞 ============
    # R2.1 的 VBATS 走 x=980 上、y=690 左，避开 C2 的 GND 符号(950,740)
    ("add_wire", {"net": "VBATS", "points": [[980, 660], [980, 690], [940, 690]]}),
    ("add_power_port", {"net_name": "VBATS", "style": "power", "x": 940, "y": 690}),
    # TAP 主干走 y=620（y=600 那条让给 R3/GND，避免两条线在同一水平线上打架）
    ("add_wire", {"net": "TAP", "points": [[1020, 660], [1020, 640], [920, 640], [920, 560]]}),
    ("add_wire", {"net": "GND", "points": [[960, 560], [1000, 560], [1000, 600]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 1000, "y": 600}),
    # TAP → IN1+(3)：x=750 下到 y=585 再横到芯片上方，最后落到 3 脚
    ("add_wire", {"net": "TAP", "points": [[920, 560], [920, 585], [750, 585], [750, 530], [760, 530]]}),
    ("add_wire", {"net": "TAP", "points": [[900, 470], [900, 585], [920, 585]]}),

    # ============ F. 比较器与过放保护 ============
    ("attach_port", {"designator": "U3", "pin": "8", "net_name": "VBATS", "style": "power", "offset": 40}),
    # 4 脚 GND：往左下走 x=730（x=740 是 LBO 主干）
    ("add_wire", {"net": "GND", "points": [[760, 520], [730, 520], [730, 510]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 730, "y": 510}),
    # LBO 主干：x=740 从 y=380 到 y=570 一条竖线
    ("add_wire", {"net": "LBO", "points": [[760, 570], [740, 570], [740, 380]]}),
    # 主干 → 低电红灯 K(640,400)。本体在 632~648，横线必须整条落在外侧
    ("add_wire", {"net": "LBO", "points": [[740, 400], [640, 400]]}),
    # 主干底端 → R5.1(660,340) 上拉
    ("add_wire", {"net": "LBO", "points": [[740, 380], [660, 380], [660, 340]]}),
    # 主干 → R4.1(860,470) 迟滞回授：x=860 与 R4 本体（866~894）留 6 单位
    ("add_wire", {"net": "LBO", "points": [[740, 440], [860, 440], [860, 470]]}),
    # 继续 → EN(3)：绕 LDO 下方从 y=520 进（x=970 避开 R3 本体 926~954）
    ("add_wire", {"net": "LBO", "points": [[860, 440], [970, 440], [970, 520], [1015, 520], [1015, 540]]}),
    # 红灯串：R6.2(580,400) → D2.1 A(600,400)
    ("add_wire", {"net": "LEDR_A", "points": [[580, 400], [600, 400]]}),
    ("attach_port", {"designator": "R6", "pin": "1", "net_name": "VBATS", "style": "power", "offset": 40}),
    # R5.2 的 VBATS 往上出（往右会正对 LBO 主干底端，直接短路）
    ("add_wire", {"net": "VBATS", "points": [[700, 340], [700, 300]]}),
    ("add_power_port", {"net_name": "VBATS", "style": "power", "x": 700, "y": 300}),

    # ============ G. 3.3V 输出与指示灯 ============
    ("attach_port", {"designator": "U2", "pin": "1", "net_name": "VBATS", "style": "power", "offset": 40}),
    # 2 脚 GND 往上出（往下会被 TAP 的 y=620 横线切）
    ("add_wire", {"net": "GND", "points": [[1015, 560], [1000, 560], [1000, 530]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 1000, "y": 530}),
    ("attach_port", {"designator": "C2", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C2", "pin": "2", "net_name": "VBATS", "style": "power"}),
    ("add_wire", {"net": "GND", "points": [[1060, 700], [1060, 660]]}),
    ("add_power_port", {"net_name": "GND", "style": "gnd", "x": 1060, "y": 660}),
    ("attach_port", {"designator": "C4", "pin": "1", "net_name": "GND", "style": "gnd"}),
    ("attach_port", {"designator": "C4", "pin": "2", "net_name": "V3V3", "style": "power", "offset": 40}),
    # V3V3 跑道 x=1120（VOUT 太靠右，符号会出图框）
    ("add_wire", {"net": "V3V3", "points": [[1105, 570], [1120, 570], [1120, 610]]}),
    ("add_wire", {"net": "V3V3", "points": [[1100, 700], [1120, 700], [1120, 610]]}),
    ("add_power_port", {"net_name": "V3V3", "style": "power", "x": 1120, "y": 610}),
    ("attach_port", {"designator": "R7", "pin": "1", "net_name": "V3V3", "style": "power", "offset": 40}),
    ("add_wire", {"net": "LEDG_A", "points": [[920, 320], [880, 320]]}),
    ("attach_port", {"designator": "D1", "pin": "2", "net_name": "GND", "style": "gnd", "offset": 40}),
]

EXPECT = {
    "VBUS": ["C1.2", "J1.A4B9", "J1.B4A9", "R8.2", "U1.4", "U1.8"],
    "GND": ["BT1.2", "BT1.4", "C1.1", "C2.1", "C3.1", "C4.1", "D1.2",
            "J1.1", "J1.2", "J1.3", "J1.4", "J1.A1B12", "J1.B1A12",
            "R3.2", "R9.2", "U1.3", "U1.9", "U2.2", "U3.4", "U4.3"],
    "VBAT": ["BT1.1", "BT1.3", "S1.1", "U1.5"],
    "VBATS": ["C2.2", "R1.1", "R2.1", "R5.2", "R6.1", "S1.2", "U2.1", "U3.8"],
    "VREF": ["R1.2", "U3.2", "U4.1", "U4.2"],
    "TAP": ["R2.2", "R3.1", "R4.2", "U3.3"],
    "LBO": ["D2.2", "R4.1", "R5.1", "U2.3", "U3.1"],
    "V3V3": ["C3.2", "C4.2", "R7.1", "U2.5"],
    "PROG": ["R9.1", "U1.2"],
    "CHRG": ["D3.2", "U1.7"],
    "LEDC_A": ["D3.1", "R8.1"],
    "LEDG_A": ["D1.1", "R7.2"],
    "LEDR_A": ["D2.1", "R6.2"],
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


def preflight(sid: str) -> list[str]:
    """布线前清关：把计划里的每条线段和所有引脚/器件本体/电源符号做几何碰撞。

    存在的意义：EDA 里一次 66 步布线要 12 分钟，错了只能整板重来；
    而布局完成后的自检只要 4 分钟，就能把必然短路的坐标提前抓出来。

    三类判据（前两类才是真短路，第三类是版面扣分）：
      A. 同线重叠：两个不同网的共线线段有重叠 → 网被合并（H09 v1 整板短 GND 就是这么来的）
      B. T 型接头：一条线段的端点落在另一条不同网线段的中段 → 两网相连
         （垂直线段中途交叉不算连接，嘉立创 EDA 不自动打结点）
      C. 线压引脚 / 穿器件本体：layout_check 的 wire_over_comp，硬 FAIL
    端点 12 单位内的一律放过：那 6~8 个单位落在引脚到自己本体的引线里，各网都必经。
    """
    pins, _segs, bodies = executor._sch_obstacles(sid)
    issues: list[str] = []
    TOL = 12

    # 汇总所有计划的线段与符号点
    # 注意：attach_port 自己会造 2 段线（引脚→外侧 40，再竖 40）并在末端摆符号。
    # 这些隐含线段过去不在自检里，结果 v5 的 VBATS 整簇并入 GND、D1.1 被拽进 V3V3
    # 都是"计划里看不出来、EDA 里却一定存在"的线造成的。这里按 attach_port 的真实公式展开。
    wires: list[tuple[int, str, tuple[float, float], tuple[float, float]]] = []
    flags: list[tuple[int, str, float, float]] = []

    def attach_expand(idx: int, args: dict) -> None:
        net = args.get("net_name") or ""
        p = executor._pin_xy(sid, args["designator"], str(args["pin"]))
        if not p.get("ok"):
            issues.append(f"step{idx:02d} attach_port {args['designator']}.{args['pin']} 查不到引脚："
                          f"{p.get('error')}")
            return
        x, y, side = int(p["value"]["x"]), int(p["value"]["y"]), p["value"]["side"]
        off = int(args.get("offset", 40))
        if off <= 0:
            off = 40
        if side == "left":
            px, py, pts = x - 40, y + off, [(x, y), (x - 40, y), (x - 40, y + off)]
        elif side == "right":
            px, py, pts = x + 40, y + off, [(x, y), (x + 40, y), (x + 40, y + off)]
        elif side in {"bottom", "down"}:
            px, py, pts = x + off, y - 40, [(x, y), (x, y - 40), (x + off, y - 40)]
        else:
            px, py, pts = x + off, y + 40, [(x, y), (x, y + 40), (x + off, y + 40)]
        for a, b in zip(pts, pts[1:]):
            wires.append((idx, net, (float(a[0]), float(a[1])), (float(b[0]), float(b[1]))))
        flags.append((idx, net, float(px), float(py)))

    for idx, (name, args) in enumerate(STEPS, 1):
        if name == "add_wire":
            pts = args.get("points") or []
            for a, b in zip(pts, pts[1:]):
                wires.append((idx, args.get("net") or "", (float(a[0]), float(a[1])),
                              (float(b[0]), float(b[1]))))
        elif name == "add_power_port":
            flags.append((idx, args.get("net_name") or "", float(args["x"]), float(args["y"])))
        elif name == "attach_port":
            attach_expand(idx, args)

    def near(p, q, tol=TOL) -> bool:
        return abs(p[0] - q[0]) <= tol and abs(p[1] - q[1]) <= tol

    for idx, net, p, q in wires:
        if p[0] != q[0] and p[1] != q[1]:
            issues.append(f"step{idx:02d} {net} 斜线段 {p}->{q}")

    # A/B：线段之间
    def on_interior(pt, a, b, tol=TOL) -> bool:
        """点是否落在轴对齐线段的内部（离两端都 > tol）。落在端点上属于正常接头。"""
        if a[0] == b[0]:
            if abs(pt[0] - a[0]) > 2:
                return False
            lo, hi = sorted((a[1], b[1]))
            return lo + tol < pt[1] < hi - tol
        if a[1] == b[1]:
            if abs(pt[1] - a[1]) > 2:
                return False
            lo, hi = sorted((a[0], b[0]))
            return lo + tol < pt[0] < hi - tol
        return False

    for i in range(len(wires)):
        i1, n1, a1, b1 = wires[i]
        for j in range(i + 1, len(wires)):
            i2, n2, a2, b2 = wires[j]
            if n1 == n2:
                continue
            same_v = a1[0] == b1[0] == a2[0] == b2[0]
            same_h = a1[1] == b1[1] == a2[1] == b2[1]
            if same_v or same_h:
                lo1, hi1 = sorted((a1[1] if same_v else a1[0], b1[1] if same_v else b1[0]))
                lo2, hi2 = sorted((a2[1] if same_v else a2[0], b2[1] if same_v else b2[0]))
                if min(hi1, hi2) - max(lo1, lo2) > 2 * TOL:
                    issues.append(f"step{i1:02d} {n1} 与 step{i2:02d} {n2} 共线重叠"
                                  f"（{a1}->{b1} / {a2}->{b2}）")
                continue
            for pt in (a1, b1):
                if on_interior(pt, a2, b2):
                    issues.append(f"step{i1:02d} {n1} 端点 {pt} 落在 step{i2:02d} {n2} 中段（T 型短接）")
            for pt in (a2, b2):
                if on_interior(pt, a1, b1):
                    issues.append(f"step{i2:02d} {n2} 端点 {pt} 落在 step{i1:02d} {n1} 中段（T 型短接）")

    # 符号点 vs 线段
    for fidx, fnet, fx, fy in flags:
        for idx, net, p, q in wires:
            if net == fnet:
                continue
            on = (min(p[0], q[0]) - 2 <= fx <= max(p[0], q[0]) + 2
                  and min(p[1], q[1]) - 2 <= fy <= max(p[1], q[1]) + 2)
            if on and not (near((fx, fy), p) or near((fx, fy), q)):
                issues.append(f"step{fidx:02d} {fnet} 符号({fx},{fy}) 落在 step{idx:02d} {net} 线上")

    # C：压引脚 / 穿本体（端点 12 单位内放过）
    # 引脚列豁免只对"本体"生效，且必须**两端都落在该器件自己的引脚上**：
    # 同一列的引脚（Type-C 四个壳脚、IC 一排脚）沿列连线必然落在本体框里，那是接线；
    # 但一条从别处横穿过来的线也常"顺带"落在这一列上 —— 那种是实打实的压引脚短路，
    # H09 v5c 的 VBATS 就是因为 C2.2 的引线横穿 C3.1 而被这条过宽的豁免放过的。
    pin_xy_by_des: dict[str, list[tuple[float, float]]] = {}
    for x, y2, who in pins:
        pin_xy_by_des.setdefault(who.rsplit(".", 1)[0], []).append((float(x), float(y2)))

    def on_own_pin_column(des: str, p, q) -> bool:
        pts = pin_xy_by_des.get(des) or []
        if len(pts) < 2:
            return False
        if p[0] == q[0]:
            col = [py for px, py in pts if abs(px - p[0]) <= 2]
            if len(col) >= 2:
                lo, hi = min(col) - TOL, max(col) + TOL
                return all(lo <= yy <= hi for yy in (p[1], q[1])) and all(
                    any(abs(px - p[0]) <= 2 and abs(py - yy) <= TOL for px, py in pts) for yy in (p[1], q[1])
                )
        if p[1] == q[1]:
            row = [px for px, py in pts if abs(py - p[1]) <= 2]
            if len(row) >= 2:
                lo, hi = min(row) - TOL, max(row) + TOL
                return all(lo <= xx <= hi for xx in (p[0], q[0])) and all(
                    any(abs(py - p[1]) <= 2 and abs(px - xx) <= TOL for px, py in pts) for xx in (p[0], q[0])
                )
        return False

    for idx, net, p, q in wires:
        for x, y2, who in pins:
            if near((x, y2), p) or near((x, y2), q):
                continue
            on = (min(p[0], q[0]) - 6 <= x <= max(p[0], q[0]) + 6
                  and min(p[1], q[1]) - 6 <= y2 <= max(p[1], q[1]) + 6)
            if on:
                issues.append(f"step{idx:02d} {net} 段 {p}->{q} 压到引脚 {who}({x},{y2})")
        for des, (x1, y1, x2, y2) in bodies:
            if on_own_pin_column(des, p, q):
                continue
            # 只有"深入"本体才算：扣掉端点 12 单位后再看是否还在框内
            xs = sorted((p[0], q[0]))
            ys = sorted((p[1], q[1]))
            seg_v = p[0] == q[0]
            if xs[1] - xs[0] > 2 * TOL:
                xs = (xs[0] + TOL, xs[1] - TOL)
            if ys[1] - ys[0] > 2 * TOL:
                ys = (ys[0] + TOL, ys[1] - TOL)
            if seg_v and xs[1] - xs[0] <= 2 * TOL:
                xs = (xs[0], xs[0])  # 竖线：x 是固定值，不做端点收缩
            if xs[1] < x1 or xs[0] > x2 or ys[1] < y1 or ys[0] > y2:
                continue
            issues.append(f"step{idx:02d} {net} 段 {p}->{q} 穿器件本体 {des}({x1},{y1},{x2},{y2})")
    return issues


def main() -> int:
    if "--check" in sys.argv:
        return verify()

    start = 1
    if "--from" in sys.argv:
        start = int(sys.argv[sys.argv.index("--from") + 1])

    op = executor.execute_action("open_schematic", {}, SID)
    print("打开原理图:", op.get("ok"), str(op.get("error") or "")[:120])
    if not op.get("ok"):
        return 1

    if start == 1 and "--no-clear" not in sys.argv:
        print("清板:", json.dumps(clear_schematic(SID), ensure_ascii=False))
        for des, lcsc, x, y, rot in PLACE:
            r = executor.execute_action(
                "place_symbol", {"lcsc": lcsc, "designator": des, "x": x, "y": y, "rotation": rot}, SID
            )
            print(f"place {des:3s} {lcsc:11s} ok={r.get('ok')} {str(r.get('error') or '')[:70]}")

    if "--place-only" in sys.argv:
        print("仅布局，退出。")
        return 0

    if "--preflight" in sys.argv:
        issues = preflight(SID)
        print(f"布线前清关: {len(issues)} 处")
        for i in issues:
            print("  ", i)
        return 0 if not issues else 3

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
        if i < start:
            continue
        r = executor.execute_action(name, args, SID)
        extra = ""
        val = r.get("value") or {}
        if isinstance(val, dict) and name == "attach_port":
            extra = f"port={val.get('portAt')} pts={val.get('points')}"
        elif isinstance(val, dict) and name == "add_wire":
            extra = f"wire={str(val)[:120]}"
        print(f"step {i:02d} {name:16s} {args.get('designator','')}.{args.get('pin','')} "
              f"{args.get('net','') or args.get('net_name','')} ok={r.get('ok')} {extra} "
              f"{str(r.get('error') or '')[:100]}")
        if not r.get("ok"):
            bad.append((i, name, r.get("error")))
    return verify(bad)


if __name__ == "__main__":
    raise SystemExit(main())
