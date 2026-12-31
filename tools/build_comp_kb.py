"""生成离线器件知识卡（data/comp_kb）：引脚定义、手册典型应用、外围参数、布局注意与来源。

依据（2026-12-31 整理）：
- 引脚偏移来自 actions/pin_table.py（立创 EDA 器件库实测几何）；
- 关键 IC 的引脚/参数/公式来自原厂或立创公开手册（卡片内 sources 记录链接）；
- 被动器件给出通用设计规则（分压、限流、RC、去耦），不编造不存在的型号参数。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from actions import pin_table  # noqa: E402

OUT = ROOT / "data" / "comp_kb"
OUT.mkdir(parents=True, exist_ok=True)

TODAY = "2026-12-31"

# ---- 从模板库汇总每个料号出现过的位号/模板/网络角色 ----
usage = defaultdict(lambda: {"templates": [], "refs": set(), "values": set(), "kinds": set(), "footprints": set()})
for f in sorted((ROOT / "template" / "library").glob("*.json")):
    t = json.loads(f.read_text(encoding="utf-8"))
    for b in t.get("bom") or []:
        u = usage[b["lcsc"]]
        u["templates"].append(t.get("id") or f.stem)
        u["refs"].add(b.get("designator", ""))
        if b.get("value"):
            u["values"].add(b["value"])
        if b.get("kind"):
            u["kinds"].add(b["kind"])
        if b.get("footprint"):
            u["footprints"].add(b["footprint"])

CARDS = {
    "C5205141": {
        "name": "AMS1117-3.3V",
        "category": "LDO 线性稳压器",
        "manufacturer": "AMS",
        "description": "1A 低压差固定 3.3V 线性稳压器，SOT-223 封装；典型压差 1.2V@1A。",
        "pins": {
            "1": {"name": "GND/ADJ", "role": "ground", "note": "固定电压版本直接接地"},
            "2": {"name": "VOUT", "role": "power_out", "note": "3.3V 输出"},
            "3": {"name": "VIN", "role": "power_in", "note": "输入电源"},
            "4": {"name": "VOUT(tab)", "role": "power_out", "note": "SOT-223 散热焊盘，与输出同电位；立创符号给出第 4 脚"},
        },
        "electrical": {"vin_range": "推荐 VIN ≥ VOUT + 1.2V（典型 5V 输入）", "vout": "3.3V", "iout_max": "1A"},
        "typical_application": [
            "固定输出版本：VIN 经 10uF 旁路电容到 GND，VOUT 经 22uF 钽电容到 GND；引脚 1(GND/ADJ) 直接接地。",
            "输入/输出电容必须靠近器件引脚放置，减小输入环路与输出 ESR 影响。",
            "SOT-223 的 tab/散热焊盘应连接 VOUT 并铺铜散热。",
        ],
        "external_components": [
            {"role": "输入旁路电容", "value": "10uF", "note": "X7R/钽电容，紧贴 VIN 引脚；原模板用 100nF 过小，应改"},
            {"role": "输出稳定电容", "value": "22uF", "note": "手册要求钽电容保证稳定性；原模板 100nF 不足，会不稳定"},
        ],
        "design_rules": [
            "AMS1117 输出电容是频率补偿的一部分，不能省或用过小容量。",
            "固定版 ADJ/GND 直接接地，不要串电阻。",
            "1A 负载时功耗 (Vin-Vout)*Iout，注意温升与散热铜箔。",
        ],
        "common_mistakes": ["把 VIN 与 VOUT 短接", "只放 100nF 输出电容", "输入电压低于 Vout+压差导致跌出稳压"],
        "sources": [
            {"title": "AMS1117 1A Low Dropout Voltage Regulator Datasheet", "url": "https://files.cdn.easygerber.com/library/datasheets/sha256/3f/3f2eb8a0ad144da9f809ab3d1713f6f563d0192c270bdcc3d9f901678207632b.pdf"},
            {"title": "AMS1117 Series Datasheet (stability 22uF tantalum)", "url": "https://uploadcdn.oneyac.com/attachments/files/brand_pdf/ams/EC/2D/ds1117.pdf"},
            {"title": "AMS1117 典型应用与输入电容说明", "url": "http://www.shturl.cc/3e6e8a34f3bfd727a87848220c4c8bf4"},
        ],
        "confidence": "high",
    },
    "C47773": {
        "name": "RT9013-33GB",
        "category": "LDO 线性稳压器",
        "manufacturer": "Richtek",
        "description": "500mA 低噪声低压差 CMOS LDO，固定 3.3V，SOT-23-5；支持 1uF 陶瓷电容稳定。",
        "pins": {
            "1": {"name": "VIN", "role": "power_in"},
            "2": {"name": "GND", "role": "ground"},
            "3": {"name": "EN", "role": "enable", "note": "高电平使能，低电平关断"},
            "4": {"name": "NC", "role": "nc", "note": "无内部连接，悬空"},
            "5": {"name": "VOUT", "role": "power_out"},
        },
        "electrical": {"vin_range": "2.2V ~ 5.5V", "vout": "3.3V", "iout_max": "500mA", "dropout": "250mV @ 500mA", "iq": "25uA typ"},
        "typical_application": [
            "VIN 与 VOUT 各接 1uF 陶瓷电容到 GND，靠近引脚。",
            "EN 高电平开启；常开时通过电阻上拉到 VIN，可通过 RC 延时实现软启动。",
            "pin4 NC 悬空。",
        ],
        "external_components": [
            {"role": "输入电容", "value": "1uF", "note": "X7R，紧贴 VIN"},
            {"role": "输出电容", "value": "1uF", "note": "低 ESR 陶瓷电容，手册标明 1uF 即可稳定"},
        ],
        "design_rules": ["EN 不可悬空，需明确拉高或由前级控制。", "VIN 不得超过 5.5V。", "pin4 NC 不接线。"],
        "common_mistakes": ["EN 悬空导致不确定开关", "把 pin4 当使能或接地"],
        "sources": [
            {"title": "Richtek RT9013 官方产品页", "url": "https://www.richtek.com/zh-cn/product-specifications/rt90/rt9013"},
            {"title": "RT9013 SOT-23-5 引脚说明（立创手册）", "url": "https://atta.szlcsc.com/upload/public/pdf/source/20230705/1D6536D82D93AC1E044F3DAE104751D9.pdf"},
        ],
        "confidence": "high",
    },
    "C17702041": {
        "name": "TP4056",
        "category": "单节锂电线性充电 IC",
        "manufacturer": "南京拓品微 / 拓微",
        "description": "1A 线性锂离子电池充电器，ESOP-8 带散热焊盘；恒流/恒压，4.2V 浮充。",
        "pins": {
            "1": {"name": "TEMP", "role": "temp_sense", "note": "温度检测；不用时必须接 GND 关闭该功能"},
            "2": {"name": "PROG", "role": "current_program", "note": "接电阻到 GND 设定充电电流"},
            "3": {"name": "GND", "role": "ground"},
            "4": {"name": "VCC", "role": "power_in", "note": "输入 4.5~5.5V 典型 USB 5V"},
            "5": {"name": "BAT", "role": "battery_out", "note": "接电池正极，4.2V 浮充"},
            "6": {"name": "STDBY", "role": "open_drain_out", "note": "充满指示，开漏低有效"},
            "7": {"name": "CHRG", "role": "open_drain_out", "note": "充电指示，开漏低有效"},
            "8": {"name": "CE", "role": "enable", "note": "高使能，接 VCC 常开"},
            "9": {"name": "EP", "role": "ground", "note": "散热焊盘，必须接 GND 并铺铜"},
        },
        "electrical": {"vcc_range": "4.5~5.5V", "vfloat": "4.2V", "ichg_max": "1A", "prog_formula": "I_CHG ≈ 1000/R_PROG（部分手册写 1200/R_PROG，1V 限流采样）"},
        "typical_application": [
            "VCC 接 5V 并放 1uF~10uF 输入电容；CE(pin8) 接 VCC 常开。",
            "PROG(pin2) 经 R_PROG 到 GND：2.4k 约 0.42~0.5A 充电电流。",
            "TEMP(pin1) 不用时必须接 GND，否则温度检测悬空可能暂停充电。",
            "CHRG(pin7)/STDBY(pin6) 为开漏低有效：LED 阳极经限流电阻接 VCC，阴极接引脚。",
            "EP(pin9) 接 GND 并大面积铺铜散热。",
        ],
        "external_components": [
            {"role": "电流设定电阻", "value": "R_PROG = 1000 / I_CHG（Ω）", "note": "如 2.4k 约 0.42A；贴近 PROG 与 GND"},
            {"role": "输入电容", "value": "1uF~10uF", "note": "VCC 到 GND，靠近 pin4"},
            {"role": "充电指示电阻", "value": "1k", "note": "LED 串电阻接 VCC，LED 阴极接 CHRG/STDBY"},
        ],
        "design_rules": ["不用 TEMP 必须接地（现有 liion 模板缺 U1.1 接地，已列入修正）。", "CE 高电平使能，不能悬空。", "大电流时散热焊盘铺铜，热量大时芯片会折返限流。"],
        "common_mistakes": ["TEMP 悬空", "CE 悬空", "LED 直接接引脚不串限流电阻", "EP 焊盘未接地"],
        "sources": [
            {"title": "TP4056X Datasheet（TEMP 不用需接地）", "url": "http://toppwr.com/uploadfile/file/20240130/65b892cad921f.pdf"},
            {"title": "TP4056 充电电流设定与引脚功能（立创手册）", "url": "https://atta.szlcsc.com/upload/public/pdf/source/20260303/6A74825CF492DB0DFA5C994B656849FA.pdf"},
        ],
        "confidence": "high",
    },
    "C504549": {
        "name": "NE555",
        "category": "定时器 IC",
        "manufacturer": "TI/通用",
        "description": "精密计时器，SOP-8；可做无稳态多谐振荡、单稳态延时、PWM。",
        "pins": {
            "1": {"name": "GND", "role": "ground"},
            "2": {"name": "TRIG", "role": "input", "note": "触发输入，低于 1/3 CONT 置输出高"},
            "3": {"name": "OUT", "role": "output", "note": "推挽输出"},
            "4": {"name": "RESET", "role": "input", "note": "低有效复位，不用时接 VCC"},
            "5": {"name": "CONT", "role": "control", "note": "控制电压，2/3 VCC；经 10nF~100nF 到 GND"},
            "6": {"name": "THRES", "role": "input", "note": "阈值输入，高于 2/3 CONT 输出低"},
            "7": {"name": "DISCH", "role": "open_collector", "note": "放电端，定时电容经 RB 接此脚"},
            "8": {"name": "VCC", "role": "power_in", "note": "4.5V~16V"},
        },
        "electrical": {"vcc_range": "4.5~16V", "astable_f": "f ≈ 1.44 / ((R1 + 2*R2) * C)", "t_high": "0.693*(R1+R2)*C", "t_low": "0.693*R2*C", "duty": "(R1+R2)/(R1+2*R2)"},
        "typical_application": [
            "无稳态：R1 接 VCC 到 DISCH(pin7)，R2 接 DISCH 到 THRES(pin6)+TRIG(pin2)，C 接 THRES 到 GND；RESET(pin4) 接 VCC；CONT(pin5) 经 100nF 到 GND。",
            "输出可驱动 LED（串限流电阻）或作为 PWM 信号。",
        ],
        "external_components": [
            {"role": "定时电容 C", "value": "按频率公式选，如 10uF 对应约 1Hz 级别", "note": "接 THRES/TRIG 到 GND"},
            {"role": "定时电阻 R1/R2", "value": "按 f 公式选；R1 不宜过小", "note": "R1 接 VCC→DISCH，R2 接 DISCH→THRES"},
            {"role": "CONT 旁路电容", "value": "100nF", "note": "pin5 到 GND，靠近芯片"},
            {"role": "电源去耦", "value": "100nF + 1uF", "note": "VCC 到 GND"},
        ],
        "design_rules": ["RESET 不用时接 VCC，不能悬空。", "标准无稳态占空比恒 >50%；要 <50% 需加二极管或反相。", "CONT 引脚加旁路电容提高抗干扰。"],
        "common_mistakes": ["RESET 悬空导致复位", "CONT 悬空未旁路", "把 NE555 直接接 3.3V 供电（低于 4.5V 最低工作电压）"],
        "sources": [
            {"title": "TI NE555 Datasheet（引脚与无稳态模式）", "url": "https://www.ti.com/lit/ds/symlink/ne555.pdf"},
            {"title": "555 无稳态频率/占空比公式", "url": "https://www.circuits-diy.com/555-astable-multivibrator"},
        ],
        "confidence": "high",
    },
    "C2887585": {
        "name": "TL431",
        "category": "可调精密基准源",
        "manufacturer": "TI/Nexperia 兼容",
        "description": "三端可调分流基准，Vref≈2.495V，SOT-23-3 封装。",
        "pins": {
            "1": {"name": "CATHODE", "role": "cathode", "note": "阴极，需注意正常工作电流方向"},
            "2": {"name": "REF", "role": "reference", "note": "参考端，阈值 2.495V"},
            "3": {"name": "ANODE", "role": "ground", "note": "阳极，接 GND"},
        },
        "electrical": {"vref": "2.495V typ", "vout_max": "36V", "min_cathode_current": "约 1mA（保证稳压）"},
        "typical_application": [
            "2.5V 基准：CATHODE 与 REF 短接，经限流电阻接 VIN，ANODE 接 GND。",
            "可调输出：VOUT = VREF * (1 + R1/R2)，分压节点接 REF，需保证阴极电流 ≥1mA。",
        ],
        "external_components": [
            {"role": "限流电阻", "value": "R = (VIN - Vka) / Ika", "note": "保证阴极电流至少约 1mA"},
            {"role": "分压电阻", "value": "按输出目标计算", "note": "REF 接分压中点，阻值不宜过大"},
        ],
        "design_rules": ["SOT-23 普通引脚：1=K、2=REF、3=A（Nexperia normal pinning）；注意与 TL432 引脚不同。", "阴极电流不足会失去稳压。"],
        "common_mistakes": ["把 TL431 当普通三极管引脚接", "限流电阻过大导致阴极电流不足"],
        "sources": [
            {"title": "Nexperia TL431 family（SOT23 normal pinning: 1 K, 2 REF, 3 A）", "url": "https://uploadcdn.oneyac.com/attachments/files/brand_pdf/nexperia/7B/81/TL431_FAM.pdf"},
            {"title": "TI TL431 Datasheet", "url": "https://www.ti.com/cn/lit/ds/symlink/tl431.pdf"},
        ],
        "confidence": "high",
    },
    "C504553": {
        "name": "LM393",
        "category": "双比较器",
        "manufacturer": "TI/通用",
        "description": "双路开路输出比较器，SOP-8；单电源或双电源工作。",
        "pins": {
            "1": {"name": "OUT1", "role": "open_collector_out"},
            "2": {"name": "IN1-", "role": "input_minus"},
            "3": {"name": "IN1+", "role": "input_plus"},
            "4": {"name": "GND", "role": "ground"},
            "5": {"name": "IN2+", "role": "input_plus"},
            "6": {"name": "IN2-", "role": "input_minus"},
            "7": {"name": "OUT2", "role": "open_collector_out"},
            "8": {"name": "VCC", "role": "power_in"},
        },
        "electrical": {"vcc_range": "2~36V（单电源）", "output": "开漏/集电极开路，需外部上拉"},
        "typical_application": [
            "输出需经上拉电阻接 VCC（或目标逻辑电源）。",
            "VCC 就近放 100nF 去耦电容。",
            "电源电压监测/低电检测：REF 接 IN-，分压接 IN+，OUT 经上拉输出状态。",
        ],
        "external_components": [
            {"role": "输出上拉电阻", "value": "1k~100k（视功耗与速度）", "note": "开漏输出不接上拉无法输出高电平"},
            {"role": "去耦电容", "value": "100nF", "note": "VCC 到 GND"},
        ],
        "design_rules": ["输出为开集，必须上拉。", "输入共模范围包含 GND（单电源可检测接近地信号）。"],
        "common_mistakes": ["输出直接当推挽用不接上拉", "忘记共地或输入超共模范围"],
        "sources": [],
        "confidence": "high",
    },
    "C129869": {
        "name": "1N4148W",
        "category": "开关二极管",
        "manufacturer": "蓝箭/晶导/丽风",
        "description": "SOD-123 小信号开关二极管，反向恢复快；Vr 75V，If 150mA。",
        "pins": {
            "1": {"name": "CATHODE", "role": "cathode", "note": "阴极（二极管色环/竖线端）"},
            "2": {"name": "ANODE", "role": "anode", "note": "阳极"},
        },
        "electrical": {"vf": "约 1.0V @ 10mA", "vr": "75V", "if": "150mA", "trr": "约 8ns"},
        "typical_application": [
            "正向导通方向：ANODE(pin2) → CATHODE(pin1)。",
            "反接钳位：阴极接被保护正电源/节点，阳极接 GND/PGND（反接或负瞬态时导通钳位）。",
            "串联防反：ANODE(pin2) 接输入，CATHODE(pin1) 接后级。",
        ],
        "external_components": [],
        "design_rules": ["注意立创库 1N4148W 的 pin1 是阴极，不要按 pin1=阳极 接反。", "仅适合小信号/钳位，不能当大电流电源防反二极管。"],
        "common_mistakes": ["引脚方向接反导致串联不通或反接钳位失效"],
        "sources": [
            {"title": "蓝箭 1N4148W Datasheet（PIN1: Cathode, PIN2: Anode）", "url": "https://www.fsbrec.com/pdf/1N4148W.pdf"},
        ],
        "confidence": "high",
    },
    "C2286": {
        "name": "KT-0603R 红色 LED",
        "category": "发光二极管",
        "manufacturer": "KENTO",
        "description": "0603 红色贴片 LED，Vf 1.8~2.4V，测试电流 20mA，功率 40mW。",
        "pins": {
            "1": {"name": "ANODE", "role": "anode", "note": "阳极（立创符号/模板方向：pin1 接限流电阻/正端）"},
            "2": {"name": "CATHODE", "role": "cathode", "note": "阴极，接 GND 或低有效驱动端"},
        },
        "electrical": {"vf": "1.8~2.4V（典型约 2.0V）", "if_test": "20mA", "pd": "40mW"},
        "typical_application": [
            "限流电阻 R = (VCC - Vf) / If；例如 3.3V、Vf=2.0V、If=2mA 时 R≈650Ω，用 1k 约 1.3mA。",
            "LED 阳极经限流电阻接正电源或 GPI0 高电平，阴极接 GND；由开漏输出驱动时阳极经电阻接 VCC，阴极接开漏引脚。",
        ],
        "external_components": [
            {"role": "限流电阻", "value": "按电流选，典型 330Ω~1k", "note": "3.3V 用 1k 约 1.3mA 指示足够"},
        ],
        "design_rules": ["必须串联限流电阻，不可直接接电源与地。", "注意阳极/阴极方向，接反不亮。"],
        "common_mistakes": ["无电阻直接接电源", "极性接反"],
        "sources": [
            {"title": "立创商城 C2286 KT-0603R 参数", "url": "https://item.szlcsc.com/2659.html"},
            {"title": "JLCPCB C2286 参数", "url": "https://jlcpcb.com/partdetail/Hubei_KentoElec-KT0603R/C2286"},
        ],
        "confidence": "high",
    },
    "C2997434": {
        "name": "Type-C 16P 母座",
        "category": "连接器",
        "manufacturer": "通用",
        "description": "USB Type-C 16P 贴片母座，仅供电/基础数据应用。",
        "pins": {
            "A4B9": {"name": "VBUS", "role": "power_in"},
            "B4A9": {"name": "VBUS", "role": "power_in"},
            "A1B12": {"name": "GND", "role": "ground"},
            "B1A12": {"name": "GND", "role": "ground"},
            "1": {"name": "外壳固定脚", "role": "ground", "note": "当前立创符号 1~4 为外壳固定脚，模板接 GND"},
            "2": {"name": "外壳固定脚", "role": "ground"},
            "3": {"name": "外壳固定脚", "role": "ground"},
            "4": {"name": "外壳固定脚", "role": "ground"},
        },
        "electrical": {"vbus": "5V 典型"},
        "typical_application": [
            "当前工程约定：A4B9/B4A9=VBUS，A1B12/B1A12=GND，1~4 外壳固定脚接 GND。",
            "VBUS 加储能/去耦电容（如 1uF~10uF），外壳固定脚与 GND 连接。",
            "若换用完整 16P 引脚符号（带 CC1/CC2），受电端需 CC1/CC2 各 5.1k 下拉到 GND 才能取得 5V。",
        ],
        "external_components": [
            {"role": "VBUS 电容", "value": "1uF~10uF", "note": "靠近连接器"},
            {"role": "CC 下拉电阻（若符号含 CC 脚）", "value": "5.1k ×2", "note": "当前简化符号无 CC 脚，换符号时必补"},
        ],
        "design_rules": ["使用前按当前符号核对引脚：1~4 为外壳固定脚接 GND。", "若换用带 CC 脚的完整符号，受电端必须补 CC 5.1k 下拉。"],
        "common_mistakes": ["换符号后漏接 CC 电阻导致 C-C 线无 5V", "VBUS/GND 弄反"],
        "sources": [],
        "confidence": "medium",
    },
    "C6515397": {
        "name": "18650 电池座",
        "category": "电池座",
        "manufacturer": "通用",
        "description": "18650 单节锂电池直插/贴片电池座，4 个固定/接触脚。",
        "pins": {
            "1": {"name": "电池+（待核对）", "role": "battery_pos", "note": "模板 BT1.1/BT1.3 接 VBAT，使用前核对丝印/封装"},
            "2": {"name": "GND（待核对）", "role": "ground", "note": "模板 BT1.2/BT1.4 接 GND"},
            "3": {"name": "电池+（待核对）", "role": "battery_pos"},
            "4": {"name": "GND（待核对）", "role": "ground"},
        },
        "electrical": {"cell": "18650 单节锂电 3.6/3.7V 标称，满电 4.2V"},
        "typical_application": ["正极接 TP4056 BAT 与系统 VBAT，负极接 GND；大电流路径加宽走线。"],
        "external_components": [],
        "design_rules": ["确认正负极与封装方向，避免反插短路。", "电池座大焊盘不要被走线穿过。"],
        "common_mistakes": ["正负极反接"],
        "sources": [],
        "confidence": "medium",
    },
    "C22355741": {
        "name": "SS-12D00-G3 拨动开关",
        "category": "开关",
        "manufacturer": "硕方/通用",
        "description": "1P2T（SPDT）三脚拨动开关，0.3A 30VDC 小电流信号/电源开关。",
        "pins": {
            "1": {"name": "THROW1", "role": "throw"},
            "2": {"name": "COM", "role": "common", "note": "中间脚为公共端"},
            "3": {"name": "THROW2", "role": "throw"},
        },
        "electrical": {"contact_rating": "约 0.3A @ 30VDC"},
        "typical_application": ["pin2 接输入或输出公共端，pin1/pin3 为两档选择；只用开/关时接 pin2 与 pin1，pin3 悬空。"],
        "external_components": [],
        "design_rules": ["中间脚 2 是 COM；不要只接 1-3（两掷之间常通/常断取决于拨动位置）。", "仅适合小电流控制信号，不能直接切 18650 大电流。"],
        "common_mistakes": ["把 1、3 当开关两端", "用微型开关切大电流"],
        "sources": [
            {"title": "SS 系列滑动开关（SPDT pin2=COM）", "url": "https://www.mouser.com/datasheet/2/60/ss-1280350.pdf"},
        ],
        "confidence": "medium",
    },
    "C5205024": {
        "name": "RM065-104 100k 电位器",
        "category": "可调电阻",
        "manufacturer": "通用",
        "description": "RM065 卧式可调电位器，100kΩ，3 脚。",
        "pins": {
            "1": {"name": "END1", "role": "terminal"},
            "2": {"name": "WIPER", "role": "wiper", "note": "中间滑动端"},
            "3": {"name": "END2", "role": "terminal"},
        },
        "electrical": {"resistance": "100kΩ", "note": "具体功率/温度系数以丝印与手册为准"},
        "typical_application": ["作变阻器（rheostat）时将 wiper(2) 与一端(3) 短接，剩余 1-2 间阻值 0~100k 可调。"],
        "external_components": [],
        "design_rules": ["作可变电阻时把 wiper 与一端短接，避免 wiper 接触不良开路。"],
        "common_mistakes": ["只接 1、3 当固定 100k 用"],
        "sources": [],
        "confidence": "medium",
    },
}

# 通用被动/分立器件通用规则（按 kind 或料号）
PASSIVE_CARDS = {
    "C5879572": {
        "name": "0603 电阻（通用占位）",
        "category": "电阻",
        "description": "0603 贴片电阻，2 脚无极性；具体阻值按电路计算选型。",
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "typical_application": ["分压、限流、上拉/下拉、RC 滤波；无极性。", "分压比 Vout=Vin*R2/(R1+R2)；限流 R=(V-Vf)/I。"],
        "design_rules": ["确认功率：0603 常见 1/10W，电流大时换封装。", "高阻分压注意输入漏电流与噪声。"],
        "sources": [],
        "confidence": "high",
    },
    "C183163": {
        "name": "100nF 16V 0603 电容（X7R）",
        "category": "电容",
        "description": "100nF 贴片陶瓷电容，0603，2 脚无极性；常用于电源去耦与高频旁路。",
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "typical_application": ["数字/模拟 IC 电源引脚就近去耦（每个电源脚 100nF 到 GND）。", "NE555 CONT 旁路、信号滤波。"],
        "design_rules": ["去耦电容必须靠近 IC 电源引脚，走线短。", "不能代替 LDO 的 10uF/22uF 储能与稳定电容。"],
        "sources": [],
        "confidence": "high",
    },
    "C2762597": {
        "name": "1uF 16V 0603 电容（X7R）",
        "category": "电容",
        "description": "1uF 贴片陶瓷电容，0603，2 脚无极性。",
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "typical_application": ["LDO 输入/输出去耦（RT9013 手册 1uF 陶瓷即可稳定）。", "局部储能、滤波。"],
        "design_rules": ["靠近 IC 引脚放置。", "耐压裕量至少 2 倍工作电压。"],
        "sources": [],
        "confidence": "high",
    },
    "C377778": {
        "name": "10uF 16V 0805 电容（X7R）",
        "category": "电容",
        "description": "10uF 贴片陶瓷电容，0805，2 脚无极性。",
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "typical_application": ["电源输入旁路（AMS1117 输入推荐 10uF）、大容量去耦、555 定时电容（10uF 对应约 Hz 级）。"],
        "design_rules": ["陶瓷电容存在直流偏压降容，重要储能/稳定场合按手册选钽电容或核对曲线。"],
        "sources": [],
        "confidence": "high",
    },
}

for lcsc in ("C269704", "C375512", "C116674", "C269707", "C325627", "C25993"):
    PASSIVE_CARDS[lcsc] = {
        "name": {"C269704": "1kΩ 1% 0603 电阻", "C375512": "47kΩ 1% 0603 电阻", "C116674": "100kΩ 1% 0603 电阻",
                 "C269707": "20kΩ 1% 0603 电阻", "C325627": "68kΩ 1% 0603 电阻", "C25993": "2.4kΩ 5% 0603 电阻"}[lcsc],
        "category": "电阻",
        "description": "0603 贴片固定电阻，2 脚无极性。",
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "typical_application": ["分压、限流、上拉/下拉；阻值见名称。"],
        "design_rules": ["无极性；注意功率与精度（1% / 5%）。"],
        "sources": [],
        "confidence": "high",
    }

# 合并并输出
index = []
all_cards = {}
for lcsc, c in {**CARDS, **PASSIVE_CARDS}.items():
    u = usage.get(lcsc, {"templates": [], "refs": set(), "values": set(), "kinds": set(), "footprints": set()})
    pins_geo = pin_table.PART_PINS.get(lcsc, {})
    card = {
        "lcsc": lcsc,
        "name": c["name"],
        "category": c["category"],
        "manufacturer": c.get("manufacturer", ""),
        "description": c["description"],
        "footprint": sorted(u["footprints"])[0] if u["footprints"] else "",
        "template_values": sorted(u["values"]),
        "template_kinds": sorted(u["kinds"]),
        "used_in_templates": sorted(set(u["templates"])),
        "pin_geometry": pins_geo,
        "pins": c.get("pins", {}),
        "electrical": c.get("electrical", {}),
        "typical_application": c.get("typical_application", []),
        "external_components": c.get("external_components", []),
        "design_rules": c.get("design_rules", []),
        "common_mistakes": c.get("common_mistakes", []),
        "sources": c.get("sources", []),
        "confidence": c.get("confidence", "medium"),
        "updated": TODAY,
    }
    all_cards[lcsc] = card
    (OUT / f"{lcsc}.json").write_text(json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
    index.append({
        "lcsc": lcsc, "name": card["name"], "category": card["category"],
        "footprint": card["footprint"], "value": "/".join(card["template_values"]),
        "description": card["description"], "confidence": card["confidence"],
        "sources": len(card["sources"]),
    })

(OUT / "index.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in index) + "\n", encoding="utf-8")

# 通用电路设计规则卡（不绑定具体料号）
FAMILIES = {
    "resistor": {
        "name": "电阻通用规则",
        "rules": [
            "欧姆定律 V=I*R；分压 Vout=Vin*R2/(R1+R2)（空载）。",
            "LED 限流 R=(VCC-Vf)/If，并核算电阻功率 P=I^2*R。",
            "上拉电阻常用 4.7k~10k（I2C 视总线电容 2.2k~4.7k）；开漏输出必须上拉。",
            "0603 常见额定 0.1W，0805 约 0.125W；超过按功耗换封装。",
        ],
    },
    "capacitor": {
        "name": "电容通用规则",
        "rules": [
            "每个 IC 电源引脚就近放 100nF 去耦到 GND；电源入口放 1uF~10uF 储能。",
            "LDO 按手册选输出电容：AMS1117 需 22uF 钽电容级稳定电容；RT9013 1uF 陶瓷即可。",
            "陶瓷电容有直流偏压降容，耐压至少 2 倍工作电压（5V 用 16V/25V 档）。",
            "去耦电容回路要短，紧贴引脚与地平面。",
        ],
    },
    "led": {
        "name": "LED 通用规则",
        "rules": [
            "必须串限流电阻；红灯 Vf≈1.8~2.4V，测试电流 20mA，指示灯用 1~5mA 即可。",
            "高电平/推挽驱动：GPIO/电源→电阻→阳极→阴极→GND；开漏低有效驱动：VCC→电阻→阳极→阴极→开漏引脚。",
            "确认器件阳极/阴极引脚编号，不同库可能 pin1=阴极。",
        ],
    },
    "diode": {
        "name": "二极管通用规则",
        "rules": [
            "电流方向：阳极(Anode)→阴极(Cathode)；立创 1N4148W pin1=Cathode、pin2=Anode。",
            "串联防反：阳极接输入、阴极接后级；对地钳位：阴极接被保护节点、阳极接 GND。",
            "小信号 1N4148 仅 150mA 级别，不适合电源主通路的防反。",
        ],
    },
    "ldo": {
        "name": "LDO 通用规则",
        "rules": [
            "VIN 必须满足 VIN ≥ VOUT + 压差（AMS1117 典型 1.2V，5V→3.3V 可行）。",
            "输入、输出去耦电容按手册选值并靠近引脚；输出电容是稳定性要求的一部分。",
            "固定版本 ADJ/GND 直接接地；EN 引脚不可悬空。",
            "功耗 P=(Vin-Vout)*Iload，注意 SOT-223/SOT-23-5 温升与散热铺铜。",
        ],
    },
    "charger": {
        "name": "锂电充电通用规则",
        "rules": [
            "TP4056：VCC 与 CE 接 5V 使能，PROG 电阻 I≈1000/Rprog，TEMP 不用必须接 GND，EP 接 GND 铺铜。",
            "CHRG/STDBY 是开漏低有效，LED 阳极经电阻接 VCC，阴极接引脚。",
            "电池正极接 BAT，电池座与系统负载共地；大电流路径短而宽。",
        ],
    },
    "power": {
        "name": "电源设计通用规则",
        "rules": [
            "先定输入/输出电压电流，再选拓扑与器件；按手册典型应用搭外围。",
            "电源入口与负载端都要有去耦，功率地与信号地单点连接。",
            "每路电源加测试点/丝印标注；上电前检查电源与地不短路。",
        ],
    },
}
(OUT / "families.json").write_text(json.dumps(FAMILIES, ensure_ascii=False, indent=2), encoding="utf-8")

print(f"cards={len(all_cards)} index={len(index)} families={len(FAMILIES)}")
