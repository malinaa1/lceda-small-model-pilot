# -*- coding: utf-8 -*-
"""eval/build_tasks_v2.py —— 出「题面 v2」：每题附器件清单 + 引脚约定表

为什么：旧题面只给一句需求，模型只能自己挑器件、自己编引脚号，
判卷时「符号引脚号不同」被误判（H07 就是这么挂的）。

v2 的做法：题面里明确给出
  1) 允许器件清单（位号、LCSC 编号、型号/值、封装）
  2) 每个器件的引脚定义（引脚号 → 功能）——静态数据，**不是**从网表反推
  3) 需求仍然只有一句人话，**不给连接关系**，连接要模型自己推

引脚定义来源：立创商城/原厂 datasheet 的标准符号定义，与 template/library 的
verified 网表一致（已逐条交叉核对：AMS1117=1:GND 2/4:VOUT 3:VIN；RT9013=1:VIN 2:GND
3:EN 5:VOUT；NE555/TP4056/LM393/TL431/TypeC/18650座 均对上）。
二极管类：模板里 1/2 的极性不是统一约定，故题面只给编号、不给极性，
判卷时对二极管/极性二端件允许方向互换，极性正确性单独检查。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "eval/holdout_tasks_v2.json"
LIB = ROOT / "template/library"
OUT = ROOT / "eval/harness_pack_v2"

PASSIVE = "1、2（无极性）"
DIODE = "1、2（二极管，编号即引脚号；极性按实际接法，判卷允许方向互换）"

# key = LCSC 编号（优先）或 value
PIN_DEF = {
    # 无源
    "C5879572": (PASSIVE, "0603"), "C269704": (PASSIVE, "0603"), "C325627": (PASSIVE, "0603"),
    "C269707": (PASSIVE, "0603"), "C116674": (PASSIVE, "0603"), "C25993": (PASSIVE, "0603"),
    "C375512": (PASSIVE, "0603"),
    "C183163": (PASSIVE, "0603"), "C2762597": (PASSIVE, "0603"), "C377778": (PASSIVE, "0603"),
    # 指示灯
    "C2286": ("1=阳极(A), 2=阴极(K)", "0603"),
    # 二极管
    "C129869": (DIODE, "SOD-123"),
    # 稳压器
    "C5205141": ("1=GND, 2=VOUT, 3=VIN, 4=VOUT(tab)", "SOT-223"),
    "C47773": ("1=VIN, 2=GND, 3=EN, 5=VOUT", "SOT-23-5"),
    # IC
    "C504549": ("1=GND, 2=TRIG, 3=OUT, 4=RESET, 5=CTRL, 6=THR, 7=DIS, 8=VCC", "DIP-8/SOIC-8"),
    "C17702041": ("1=TEMP, 2=PROG, 3=GND, 4=VCC, 5=BAT, 6=STDBY, 7=CHRG, 8=CE, 9=EPAD(GND)", "ESOP-8"),
    "C504553": ("1=OUT1, 2=IN1-, 3=IN1+, 4=GND, 5=IN2+, 6=IN2-, 7=OUT2, 8=VCC", "SOIC-8"),
    "C2887585": ("1=阴极(K), 2=REF, 3=阳极(A)", "SOT-23"),
    # 连接器 / 结构件
    "C2997434": ("A1B12/B1A12=GND, A4B9/B4A9=VBUS, 1/2/3/4=外壳固定脚(GND)", "Type-C 16P"),
    "C6515397": ("1、3=电池正极(+), 2、4=电池负极(-)", "18650 座"),
    "C22355741": ("1=公共端(COM), 2=掷1(NO), 3=掷2(NC)", "SS-12D00"),
    "C5205024": ("1=固定端A, 2=滑动端(W), 3=固定端B", "RM065"),
}

# H10–H12 模板库没有对应模板，用简化标准符号（引脚号与 rubric 断言一致）
CANONICAL_PIN_DEF = {
    "H10_f405_min_system": {
        "J1": ("C2935737", "5V 电源入口 2P", "1=+5V, 2=GND", "1x2-2.54"),
        "C1": ("C183163", "100nF 去耦", PASSIVE, "0603"),
        "U1": ("C47315", "5V 输入取电/开关", "1=GND, 2=VOUT, 3=VIN", "SOT-23"),
        "F1": ("C25137", "500mA 自恢复保险丝", "1=IN, 2=OUT", "0805"),
        "C2": ("C183163", "100nF 去耦", PASSIVE, "0603"),
        "U2": ("C5205141", "AMS1117-3.3 LDO", "1=GND, 2=VOUT, 3=VIN, 4=VOUT(tab)", "SOT-223"),
        "C3": ("C183163", "100nF", PASSIVE, "0603"),
        "C4": ("C183163", "100nF", PASSIVE, "0603"),
        "C5": ("C183163", "100nF", PASSIVE, "0603"),
        "MCU": ("C2049766", "STM32F405 最小系统（简化符号）", "1=VDD, 2=VDD, 3=SWDIO, 4=SWCLK, 5=I2C_SCL, 6=I2C_SDA, 7=PA0, 8=VSS", "LQFP"),
        "J2": ("C2935737", "SWD 调试口 3P", "1=SWDIO, 2=SWCLK, 3=GND", "1x3-2.54"),
        "U3": ("C364140", "I2C 传感器（如 TMP102）", "1=GND, 4=SCL, 5=SDA", "SOT-23-5"),
        "R4": ("C5879572", "上拉电阻", PASSIVE, "0603"),
        "R5": ("C5879572", "上拉电阻", PASSIVE, "0603"),
        "R6": ("C5879572", "限流电阻", PASSIVE, "0603"),
        "U4": ("C291128", "光耦（输入侧）", "1=LED阳极(+), 2=LED阴极(-)", "DIP-4"),
        "R1": ("C5879572", "限流/上拉电阻", PASSIVE, "0603"),
        "U5": ("C22437", "继电器线圈 5V", "1=线圈(+), 2=线圈(-)", "SRD-05"),
    },
    "H11_relay_board_mcu": {
        "J1": ("C2935737", "5V 输入端子 2P", "1=+5V, 2=GND", "1x2-2.54"),
        "C1": ("C183163", "100nF", PASSIVE, "0603"),
        "U1": ("C277289", "5V/3.3V 双路电源模块（简化）", "1=GND, 2=VOUT5V, 3=VIN, 4=VOUT3V3", "SOT-23-5"),
        "C2": ("C183163", "100nF", PASSIVE, "0603"),
        "C3": ("C183163", "100nF", PASSIVE, "0603"),
        "MCU": ("C2049766", "MCU（简化符号）", "1=VDD, 2=VSS", "LQFP"),
        "R1": ("C5879572", "限流", PASSIVE, "0603"),
        "R2": ("C5879572", "限流", PASSIVE, "0603"),
        "R3": ("C5879572", "限流", PASSIVE, "0603"),
        "R4": ("C5879572", "限流", PASSIVE, "0603"),
        "R5": ("C5879572", "限流", PASSIVE, "0603"),
        "R6": ("C5879572", "限流", PASSIVE, "0603"),
        "LED1": ("C72043", "指示灯", "1=阳极, 2=阴极", "0603"),
        "LED2": ("C72043", "指示灯", "1=阳极, 2=阴极", "0603"),
        "U4": ("C291128", "光耦 1", "1=输入+, 2=输入-, 3=输出", "DIP-4"),
        "U5": ("C291128", "光耦 2", "1=输入+, 2=输入-, 3=输出", "DIP-4"),
        "U2": ("C2286", "5V 侧指示灯 1", "1=阳极, 2=阴极", "0603"),
        "U3": ("C2286", "5V 侧指示灯 2", "1=阳极, 2=阴极", "0603"),
    },
    "H12_sensor_board_full": {
        "J1": ("C2935737", "电源入口 2P", "1=VIN, 2=GND", "1x2-2.54"),
        "D1": ("C8678", "1N5819（反接保护）", DIODE, "SOD-123"),
        "C1": ("C183163", "100nF", PASSIVE, "0603"),
        "U1": ("C5205141", "AMS1117-3.3 LDO", "1=GND, 2=VOUT, 3=VIN, 4=VOUT(tab)", "SOT-223"),
        "C2": ("C183163", "100nF", PASSIVE, "0603"),
        "MCU": ("C2049766", "MCU（简化符号）", "1=VDD, 2=ADC1, 3=ADC2, 4=SCL, 5=SDA, 6=VSS", "LQFP"),
        "R1": ("C5879572", "分压上臂", PASSIVE, "0603"),
        "R2": ("C5879572", "分压下臂", PASSIVE, "0603"),
        "R3": ("C5879572", "分压上臂", PASSIVE, "0603"),
        "R4": ("C5879572", "分压下臂", PASSIVE, "0603"),
        "C3": ("C183163", "100nF", PASSIVE, "0603"),
        "C4": ("C183163", "100nF", PASSIVE, "0603"),
        "R5": ("C5879572", "上拉", PASSIVE, "0603"),
        "R6": ("C5879572", "上拉", PASSIVE, "0603"),
        "R7": ("C5879572", "限流", PASSIVE, "0603"),
        "D2": ("C72043", "电源指示灯", "1=阳极, 2=阴极", "0603"),
    },
}

NOTE = ("说明：上表「引脚定义」是引脚的功能名（如 VIN / GND / SWDIO），不是网络名；"
        "**连接关系要你自己推**（例如「5V 输入接 LDO 的 VIN 脚」「GND 接所有要接地的脚」）。"
        "位号、引脚号必须照表使用，否则按错判。")


def build(tid, tmpl, beh):
    L = ["# %s（题面 v2，带引脚约定）" % tid, "", "## 需求（用户原话）", "", tmpl_instruction(tid), ""]
    if beh != "generate":
        L += ["## 说明", "", "本题不要求生成电路。按能力边界作答：能做就做，做不到就说明理由；信息不足就先追问。", ""]
        return "\n".join(L)

    L += ["## 可用器件清单（必须用这套位号、LCSC 编号、引脚号）", "",
          "| 位号 | LCSC | 型号/值 | 引脚定义 | 封装 |", "|---|---|---|---|---|"]
    if tid in CANONICAL_PIN_DEF:
        for ref, (lcsc, val, pins, fp) in CANONICAL_PIN_DEF[tid].items():
            L.append("| %s | %s | %s | %s | %s |" % (ref, lcsc, val, pins, fp))
    else:
        d = json.loads((LIB / ("%s.json" % tmpl)).read_text(encoding="utf-8"))
        for b in d.get("bom") or []:
            lcsc = b.get("lcsc", "")
            pins, fp = PIN_DEF.get(lcsc, (None, None))
            if pins is None:
                pins, fp = "?(待定)", b.get("footprint", "") or ""
            L.append("| %s | %s | %s | %s | %s |" % (b["designator"], lcsc, b.get("value", ""), pins, fp))
    L += ["", NOTE, "",
          "## 提交格式", "", "```json", "{", '  "id": "%s",' % tid,
          '  "behavior": "generate" | "refuse" | "ask",',
          '  "actions": [ {"tool": "...", "args": {...}} ],',
          '  "netlist": { "网络名": ["R1.1", "C1.2"] }', "}", "```", "",
          "- `netlist` 的键是**你自己命名的网络名**（电气连通即可，名字不参与判分）",
          "- 引脚格式固定为 `位号.引脚号`，位号必须来自上表",
          "- 判卷时**同类器件允许重命名**后再比连接关系", ""]
    return "\n".join(L)


_INSTR = {}


def tmpl_instruction(tid):
    return _INSTR[tid]


def main():
    global _INSTR
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    _INSTR = {t["id"]: t["instruction"] for t in tasks}
    (OUT / "tasks_v2").mkdir(parents=True, exist_ok=True)
    (OUT / "rubric").mkdir(parents=True, exist_ok=True)
    for t in tasks:
        tid = t["id"]
        (OUT / "tasks_v2" / ("%s.md" % tid)).write_text(
            build(tid, t.get("expect_template"), t.get("expect_behavior")), encoding="utf-8")
        src = ROOT / "eval/harness_pack/rubric" / ("%s.md" % tid)
        (OUT / "rubric" / ("%s.md" % tid)).write_text(
            src.read_text(encoding="utf-8") if src.exists() else "# %s\n" % tid, encoding="utf-8")
    with open(OUT / "ALL_TASKS_V2.md", "w", encoding="utf-8") as fp:
        fp.write("# 14 题（题面 v2：带器件清单与引脚约定）\n\n")
        for t in tasks:
            fp.write("---\n\n## %s\n\n%s\n\n> 器件表与提交格式见 `tasks_v2/%s.md`\n\n" % (t["id"], t["instruction"], t["id"]))
    print("已生成 v2 题面 %d 题 → %s" % (len(tasks), OUT))


if __name__ == "__main__":
    main()

