"""生成 DesignSpec（设计方向→结构化规格）schema 与初始样本集。

用途：后续做“用户给方向，离线模型先抽取规格→查手册→选块→执行→回读”的 SFT 数据。
本文件只生成文本规格，不涉及 EDA 执行；样本按类别覆盖电源、充电、定时、滤波、分压、保护、接口等。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OUT = ROOT / "data" / "design_specs"
OUT.mkdir(parents=True, exist_ok=True)

SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "title": "DesignSpec",
    "type": "object",
    "required": ["goal", "category", "blocks"],
    "properties": {
        "goal": {"type": "string", "description": "一句话设计目标（英文 snake_case）"},
        "category": {"type": "string", "enum": ["power", "charger", "timer", "filter", "divider", "adc_frontend", "protection", "interface", "indicator"]},
        "power": {
            "type": "object",
            "properties": {
                "vin": {"type": ["number", "string"]},
                "vout": {"type": ["number", "string"]},
                "imax_mA": {"type": "number"},
                "input_type": {"type": "string", "enum": ["dc", "usb_c", "battery", "unspecified"]},
            },
        },
        "features": {"type": "array", "items": {"type": "string"}},
        "blocks": {"type": "array", "items": {"type": "string"}, "description": "需要的电路功能块，与 template library 对应"},
        "constraints": {
            "type": "object",
            "properties": {
                "board_layers": {"type": ["integer", "null"]},
                "size": {"type": "string"},
                "offline": {"type": "boolean"},
                "indicator": {"type": "boolean"},
            },
        },
        "notes": {"type": "string"},
    },
}
(OUT / "design_spec.schema.json").write_text(json.dumps(SCHEMA, ensure_ascii=False, indent=2), encoding="utf-8")

rows = []


def add(cat, goal, instr, power=None, features=None, blocks=None, constraints=None, template=None, notes=""):
    rows.append({
        "id": f"spec_{len(rows)+1:03d}",
        "category": cat,
        "instruction": instr,
        "spec": {
            "goal": goal,
            "category": cat,
            "power": power or {},
            "features": features or [],
            "blocks": blocks or [],
            "constraints": constraints or {"offline": True},
            "notes": notes,
        },
        "expected_template": template,
        "expected_tools": ["search_component", "get_component_spec", "place_symbol", "attach_port", "add_wire", "read_schematic_netlist"],
        "status": "text_only",
    })


# 1) 单路 LDO + 指示灯
for i, (vin, vout, imax, style) in enumerate([
    (5, 3.3, 500, "口语"), (5, 3.3, 300, "正式"), (5, 3.3, 800, "带约束"), (9, 3.3, 500, "口语"), (5, 3.3, 500, "强调指示"),
]):
    instr = {
        "口语": f"帮我把 {vin}V 降到 {vout}V，带个电源指示灯",
        "正式": f"设计一个输入 {vin}V、输出 {vout}V、最大电流 {imax}mA 的稳压电路，并包含电源指示功能",
        "带约束": f"用 LDO 把 {vin}V 转成 {vout}V，电流不超过 {imax}mA，加指示灯，体积尽量小",
        "强调指示": f"{vin}V 转 {vout}V 给单片机供电，{imax}mA 以内，要有 LED 指示上电",
    }[style]
    add("power", "ldo_single_with_indicator", instr,
        {"vin": vin, "vout": vout, "imax_mA": imax}, ["power_indicator"], ["ldo", "led_indicator"],
        {"size": "small" if style == "带约束" else "normal", "indicator": True, "offline": True},
        "single_ldo_with_indicator", "AMS1117-3.3V：输入 10uF、输出 22uF 钽电容，LED 限流电阻 1k")

# 2) 带使能/软启动 LDO
for i, (vin, vout, en, ss) in enumerate([(5, 3.3, True, True), (5, 3.3, True, False), (3.7, 3.3, True, True), (5, 3.3, False, False), (5, 3.3, True, True)]):
    instr = f"{vin}V 转 {vout}V 低噪声 LDO" + ("，带 EN 使能" if en else "") + ("和软启动" if ss else "") + "，带电源灯"
    add("power", "ldo_enable_softstart", instr,
        {"vin": vin, "vout": vout, "imax_mA": 500}, (["enable"] if en else []) + (["soft_start"] if ss else []) + ["power_indicator"],
        ["ldo_enable_softstart"], {"indicator": True, "offline": True}, "ldo_with_enable_softstart",
        "RT9013-33GB：1=Vin 2=GND 3=EN 4=NC 5=Vout，1uF 陶瓷电容稳定")

# 3) 两级级联 LDO
for vin, v33, v25, note in [(5, 3.3, 2.5, "5V→3.3V→2.5V 两级稳压，带 2.5V 指示灯"), (5, 3.3, 2.5, "需要 3.3V 和 2.5V 两路输出，从 5V 输入串级降压"),
                            (5, 3.3, 2.5, "先 5V 转 3.3V，再由 3.3V 转 2.5V，加 LED 指示"), (5, 3.3, 2.5, "两路 LDO 级联，输出 3.3V 和 2.5V"),
                            (5, 3.3, 2.5, "5V 输入的两级 LDO 电源，3.3V/2.5V 输出")]:
    add("power", "ldo_cascade_3v3_2v5", note, {"vin": vin, "vout": [v33, v25], "imax_mA": 500},
        ["power_indicator", "two_stage"], ["ldo_cascade"], {"offline": True}, "cascade_ldo_5v_33_25",
        "两片 AMS1117：每级输入 10uF/输出 22uF，注意级间去耦")

# 4) 锂电充电 + 稳压 + 低电检测
for instr in [
    "Type-C 5V 给 18650 充电，带 3.3V 输出和低电指示灯",
    "做一个 USB-C 充单节锂电池的方案，TP4056 充电，再加 3.3V LDO 和电池低压提示",
    "5V Type-C 输入，TP4056 充 18650，开关控制后级，RT9013 输出 3.3V，LM393 做低电检测",
    "单节 18650 充电 + 3.3V 稳压 + 充电/低电 LED 指示",
    "便携设备供电：Type-C 充电 18650，3.3V 输出，电池低压 LED 报警",
]:
    add("charger", "liion_charger_3v3_guard", instr, {"vin": 5, "vout": 3.3, "input_type": "usb_c", "imax_mA": 300},
        ["charging", "power_indicator", "low_battery_indicator", "switch"], ["usb_c_input", "tp4056_charger", "ldo_3v3", "comparator_monitor"],
        {"offline": True}, "liion_charger_3v3_guard",
        "TP4056 TEMP 不用必须接地；Type-C 受电需 CC 5.1k 下拉；EP 接地")

# 5) 555 双 LED 可调闪烁
for instr in [
    "用 NE555 做一个双 LED 交替闪烁电路，频率可调",
    "555 多谐振荡器驱动两个 LED 轮流亮，用电位器调速度",
    "做一个可调闪烁灯：NE555 + 100k 电位器 + 双 LED",
    "5V 供电，555 无稳态输出方波，两个 LED 交替亮灭",
    "555 定时器做 LED 闪烁器，带电源去耦",
]:
    add("timer", "ne555_dual_led_astable", instr, {"vin": 5, "vout": 5, "input_type": "dc"},
        ["adjustable_frequency", "dual_led"], ["ne555_astable", "led_indicator"],
        {"offline": True}, "dual_led_555_pot",
        "NE555 RESET 接 VCC、CONT 100nF 旁路；f=1.44/((R1+2R2)C)")

# 6) 电阻分压 + RC
for instr in [
    "5V 分压到 3.3V 并做 RC 滤波",
    "把 5V 信号用两个电阻分压，再加 RC 低通",
    "做一个分压采样电路并滤波",
    "5V 转约 3.3V 的电阻分压网络，输出并电容",
    "简单的电阻分压 + 滤波电路",
]:
    add("divider", "resistor_divider_rc", instr, {"vin": 5, "vout": 3.3, "input_type": "dc"},
        ["rc_filter"], ["resistor_divider", "rc_lowpass"], {"offline": True}, "resistor_divider_rc",
        "分压比 Vout=Vin*R2/(R1+R2)，考虑 ADC 输入阻抗")

# 7) 两级 RC 低通
for instr in [
    "做一个两级 RC 低通滤波器",
    "信号经过两节 RC 滤波，降低高频噪声",
    "5V 输入的两级 RC 模拟滤波电路",
    "两级 RC 网络滤除纹波",
    "为 ADC 前级做二阶梯 RC 抗混叠滤波",
]:
    add("filter", "two_stage_rc_lowpass", instr, {"vin": "analog", "input_type": "dc"},
        ["low_pass"], ["rc_lowpass_stage1", "rc_lowpass_stage2"], {"offline": True}, "two_stage_rc_lowpass",
        "截止频率 f=1/(2πRC)，级联需考虑前后级负载效应")

# 8) 双通道 ADC 前端
for instr in [
    "做两路 5V 到 3.3V 的 ADC 输入分压滤波",
    "两通道 ADC 采样前端：20k 分压 + 100nF 滤波",
    "两个模拟通道分别分压到 3.3V 范围给单片机 ADC",
    "双路电压采样调理电路，5V 输入",
    "两路分压电容滤波的 ADC 前端",
]:
    add("adc_frontend", "dual_channel_adc_front", instr, {"vin": 5, "vout": 3.3, "input_type": "dc"},
        ["two_channel"], ["adc_divider_rc", "adc_divider_rc"], {"offline": True}, "dual_channel_adc_front",
        "分压后并 100nF 供 SAR ADC 采样保持")

# 9) 反接保护链（当前模板为连通性基准，需按二极管方向复核）
for instr in [
    "5V 输入做反接保护和钳位滤波",
    "输入电源防反接 + 钳位 + RC 滤波",
    "5V 电源入口反接保护电路",
    "保护 5V 输入：防反、钳位、滤波",
    "做一个输入保护链，二极管钳位和 RC 滤波",
]:
    add("protection", "reverse_polarity_clamp", instr, {"vin": 5, "input_type": "dc"},
        ["reverse_protection", "clamp", "filter"], ["protection_chain"], {"offline": True}, "reverse_polarity_clamp",
        "注意 1N4148W pin1=Cathode,pin2=Anode；当前模板 L2_07 为连通性基准，电气方向待复核")

# 10) 二极管 OR 供电
for instr in [
    "两路电源用二极管做 OR 合路",
    "5V 和电池双电源经二极管切换供电",
    "二极管或门电源选择电路",
    "两个输入电源用二极管合路，防止倒灌",
    "做一路二极管 OR 供电",
]:
    add("power", "diode_or_gate", instr, {"input_type": "dc"}, ["power_or"],
        ["diode_or"], {"offline": True}, "diode_or_gate", "二极管方向：输入接阳极，公共输出在阴极")

# 11) Type-C 输入 + 18650 + 555 呼吸灯
for instr in [
    "Type-C 供电，18650 备用，555 做呼吸灯",
    "做一个 Type-C 输入带电池和 555 呼吸灯的小板",
    "USB-C 5V 输入 + 18650 电池 + NE555 呼吸 LED",
    "Type-C 充电 18650，555 定时器驱动呼吸灯",
    "综合电源小板：Type-C、18650、555 呼吸灯",
]:
    add("indicator", "breath555_typec_liion", instr, {"vin": 5, "input_type": "usb_c"},
        ["breathing_led", "battery_backup"], ["usb_c_input", "liion", "ne555_breath"], {"offline": True},
        "breath555_typec_liion", "复杂模板；注意 Type-C CC 电阻与 TP4056 TEMP")

# 12) 三抽头分压 + LED
for instr in [
    "做一个多抽头电阻分压网络并带 LED",
    "5V 输入的三档分压输出，每一档加滤波",
    "三个分压抽头 + 电容滤波 + 指示灯",
    "电阻链分压多路输出",
    "做一组多抽头分压电路",
]:
    add("divider", "three_tap_divider", instr, {"vin": 5, "input_type": "dc"},
        ["multi_tap", "filter"], ["resistor_ladder", "rc_filter"], {"offline": True}, "three_tap_divider",
        "当前模板未标记 placeable，后续可扩为可执行模板")

# 13) 双 LED 状态延时（RC 延时）
for instr in [
    "做两路 LED 状态指示带 RC 延时",
    "5V 输入，两个 LED 分别由 RC 延时点亮",
    "双 LED 延时显示电路",
    "用 RC 网络给两个 LED 做延时指示",
    "双路 LED + 电容延时",
]:
    add("indicator", "dual_led_state_delay", instr, {"vin": 5, "input_type": "dc"},
        ["delay", "dual_led"], ["rc_delay", "led_indicator"], {"offline": True}, "dual_led_state_delay",
        "当前模板未标记 placeable，后续补齐")

(OUT / "spec_seed.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
print(f"schema + seed={len(rows)} -> {OUT}")
