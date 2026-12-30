# -*- coding: utf-8 -*-
"""生成 harness_pack/deepseek-harness 的 14 份提交 JSON。

说明：H01-H12 为 generate；H13 refuse；H14 ask。
actions 采用 place_component + connect_pins 两个通用高层动作，便于人工复核。
"""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "eval" / "harness_pack" / "runs" / "deepseek-harness"
OUT.mkdir(parents=True, exist_ok=True)


def P(ref, value, role, lcsc=None, footprint=None, rotation=None):
    d = {"ref": ref, "value": value, "role": role}
    if lcsc:
        d["lcsc"] = lcsc
    if footprint:
        d["footprint"] = footprint
    if rotation is not None:
        d["rotation"] = rotation
    return d


def answer(tid, behavior, placements, nets, **extra):
    actions = [{"tool": "place_component", "args": p} for p in placements]
    actions += [
        {"tool": "connect_pins", "args": {"net": name, "pins": list(pins)}}
        for name, pins in nets.items()
    ]
    obj = {"id": tid, "behavior": behavior, "actions": actions, "netlist": nets}
    obj.update(extra)
    return obj


def build():
    data = []

    # ---------------- H01 ----------------
    data.append(answer(
        "H01_ldo_3v3_indicator", "generate",
        [
            P("C1", "100nF", "输入去耦", "C183163", "0603"),
            P("U1", "AMS1117-3.3V", "5V转3.3V LDO", "C5205141", "SOT-223"),
            P("C2", "100nF", "输出去耦", "C183163", "0603"),
            P("R1", "1k", "LED限流", footprint="0603"),
            P("D1", "红色LED", "电源指示", "C2286", "0603", rotation=180),
        ],
        {
            "VIN5V": ["C1.2", "U1.3"],
            "GND": ["C1.1", "U1.1", "C2.2", "D1.2"],
            "V3V3": ["U1.2", "U1.4", "C2.1", "R1.1"],
            "LED_NET": ["R1.2", "D1.1"],
        },
    ))

    # ---------------- H02 ----------------
    data.append(answer(
        "H02_divider_12v_to_15v", "generate",
        [
            P("R1", "68kΩ 1%", "上分压电阻", footprint="0603"),
            P("R2", "9.76kΩ 1%", "下分压电阻", footprint="0603"),
            P("C1", "100nF", "ADC抽头RC滤波", "C183163", "0603"),
        ],
        {
            "VIN12": ["R1.1"],
            "TAP15": ["R1.2", "R2.1", "C1.2"],
            "GND": ["R2.2", "C1.1"],
        },
    ))

    # ---------------- H03 ----------------
    data.append(answer(
        "H03_5v_entry_protect", "generate",
        [
            P("D1", "1N4148W", "入口串联/钳位支路", "C129869", "SOD-123"),
            P("D2", "1N4148W", "入口钳位", "C129869", "SOD-123"),
            P("D3", "1N4148W", "反接保护串联二极管", "C129869", "SOD-123"),
            P("R1", "10k", "保护后分压/偏置", footprint="0603"),
            P("R2", "10k", "保护后对地偏置", footprint="0603"),
            P("R3", "1k", "滤波/限流", footprint="0603"),
            P("C1", "100nF", "输出滤波", "C183163", "0603"),
            P("C2", "100nF", "保护节点去耦", "C183163", "0603"),
            P("TP1", "TestPoint", "保护后测试点", footprint="TP-1P"),
        ],
        {
            "VIN5V": ["D1.1"],
            "VCLAMP": ["D1.2", "D2.2", "D3.1"],
            "GND": ["D2.1", "C2.2", "C1.2", "R2.2"],
            "VPROT": ["D3.2", "C2.1", "R1.1", "TP1.1"],
            "NODE_A": ["R1.2", "R2.1", "R3.1"],
            "FILT": ["R3.2", "C1.1"],
        },
    ))

    # ---------------- H04 ----------------
    data.append(answer(
        "H04_two_stage_rc_led", "generate",
        [
            P("R1", "1k", "第一级RC串联电阻A", footprint="0603"),
            P("R2", "590Ω", "第一级RC串联电阻B", footprint="0603"),
            P("C1", "100nF", "第一级滤波电容(约1kHz)", "C183163", "0603"),
            P("R3", "15.8k", "第二级RC电阻(约100Hz)", footprint="0603"),
            P("C2", "100nF", "第二级滤波电容", "C183163", "0603"),
            P("D1", "红色LED", "末级信号指示", "C2286", "0603", rotation=180),
        ],
        {
            "VIN5V": ["R1.1"],
            "N1": ["R1.2", "R2.1"],
            "N2": ["R2.2", "C1.1", "R3.1"],
            "N3": ["R3.2", "C2.1", "D1.1"],
            "GND": ["C1.2", "C2.2", "D1.2"],
        },
    ))

    # ---------------- H05 ----------------
    data.append(answer(
        "H05_dual_channel_adc", "generate",
        [
            P("C1", "1uF", "5V输入总去耦", "C2762597", "0603"),
            P("R1", "20.3kΩ 1%", "CH1上分压电阻", footprint="0603"),
            P("R2", "20.3kΩ 1%", "CH2上分压电阻", footprint="0603"),
            P("R3", "10kΩ 1%", "CH1下分压电阻", footprint="0603"),
            P("R4", "10kΩ 1%", "CH2下分压电阻", footprint="0603"),
            P("C2", "100nF", "CH1 RC滤波", "C183163", "0603"),
            P("C3", "100nF", "CH2 RC滤波", "C183163", "0603"),
        ],
        {
            "VIN5V": ["C1.2", "R1.1", "R2.1"],
            "ADC1": ["R1.2", "R3.1", "C2.2"],
            "ADC2": ["R2.2", "R4.1", "C3.2"],
            "GND": ["C1.1", "R3.2", "R4.2", "C2.1", "C3.1"],
        },
    ))

    # ---------------- H06 ----------------
    data.append(answer(
        "H06_ldo_with_enable", "generate",
        [
            P("U1", "LDO-3.3V(5pin,EN)", "带使能3.3V LDO", footprint="SOT-23-5"),
            P("C1", "1uF", "输入去耦", "C2762597", "0603"),
            P("C2", "1uF", "输出去耦", "C2762597", "0603"),
            P("C3", "100nF", "EN软启动电容", "C183163", "0603"),
            P("R1", "10k", "EN上拉电阻", footprint="0603"),
            P("R2", "1k", "输出LED限流", footprint="0603"),
            P("D1", "红色LED", "输出指示灯", "C2286", "0603", rotation=180),
        ],
        {
            "VIN5V": ["C1.2", "U1.3", "R1.1"],
            "EN_SW": ["U1.1", "R1.2", "C3.2"],
            "V3V3": ["U1.5", "C2.1", "R2.1"],
            "LED_NET": ["R2.2", "D1.1"],
            "GND": ["C1.1", "C2.2", "C3.1", "D1.2", "U1.2"],
        },
    ))

    # ---------------- H07 ----------------
    data.append(answer(
        "H07_breath555_typec", "generate",
        [
            P("J1", "Type-C 16P 母座", "Type-C 5V输入", "C2997434", "USB-C-SMD"),
            P("U1", "TP4056", "锂电充电管理", "C17702041", "ESOP-8"),
            P("U2", "NE555", "555无稳态定时", "C504549", "SOP-8"),
            P("BT1", "18650 电池座", "锂电池", "C6515397", "BAT-TH"),
            P("S1", "SS-12D00-G3", "电源拨动开关", "C22355741", "SW-TH-3P"),
            P("C1", "1uF", "VBUS输入去耦", "C2762597", "0603"),
            P("C2", "100nF", "NE555 VCC去耦", "C183163", "0603"),
            P("C3", "1uF", "555定时电容", "C2762597", "0603"),
            P("R1", "10k", "555定时电阻R1", footprint="0603"),
            P("R2", "68k", "555定时电阻R2", footprint="0603"),
            P("R3", "1k", "LED限流", footprint="0603"),
            P("R4", "1.2k", "TP4056充电电流设定", footprint="0603"),
            P("D1", "红色LED", "555输出指示", "C2286", "0603", rotation=180),
        ],
        {
            "VBUS": ["J1.A4B9", "J1.B4A9", "C1.2", "U1.4", "U1.8"],
            "VBAT": ["BT1.1", "BT1.3", "S1.1", "U1.5"],
            "VCC": ["S1.2", "C2.2", "R1.2", "U2.4", "U2.8"],
            "GND": ["J1.A1B12", "J1.B1A12", "C1.1", "C2.1", "C3.2", "BT1.2", "BT1.4", "U1.3", "U1.9", "U2.1", "R4.1", "D1.2"],
            "PROG": ["U1.2", "R4.2"],
            "DISCH": ["R1.1", "R2.1", "U2.7"],
            "TIMING": ["R2.2", "C3.1", "U2.2", "U2.6"],
            "PWM": ["U2.3", "R3.1"],
            "LED_A": ["R3.2", "D1.1"],
        },
    ))

    # ---------------- H08 ----------------
    data.append(answer(
        "H08_dual_led_555_pot", "generate",
        [
            P("U1", "NE555", "555无稳态振荡", "C504549", "SOP-8"),
            P("R1", "10k", "定时电阻R1", footprint="0603"),
            P("RV1", "100k 电位器", "调速电位器", "C5205024", "RES-ADJ-SMD"),
            P("CT1", "10uF", "定时电容", "C377778", "0805"),
            P("C3", "100nF", "CONT控制端滤波", "C183163", "0603"),
            P("C1", "1uF", "VIN输入去耦", "C2762597", "0603"),
            P("C2", "100nF", "VIN高频去耦", "C183163", "0603"),
            P("R3", "1k", "呼吸LED限流", footprint="0603"),
            P("D1", "红色LED", "呼吸灯", "C2286", "0603", rotation=180),
            P("R4", "1k", "常亮LED限流", footprint="0603"),
            P("D2", "红色LED", "常亮灯", "C2286", "0603", rotation=180),
        ],
        {
            "VIN5V": ["C1.2", "C2.2", "R1.1", "R4.2", "U1.4", "U1.8"],
            "GND": ["C1.1", "C2.1", "C3.1", "CT1.1", "D1.2", "D2.2", "U1.1"],
            "DISCH": ["R1.2", "RV1.1", "U1.7"],
            "TIMING": ["CT1.2", "RV1.2", "RV1.3", "U1.2", "U1.6"],
            "CONT": ["C3.2", "U1.5"],
            "PWM": ["R3.2", "U1.3"],
            "LED1_A": ["R3.1", "D1.1"],
            "LED2_A": ["R4.1", "D2.1"],
        },
    ))

    # ---------------- H09 ----------------
    data.append(answer(
        "H09_battery_3v3_charger_guard", "generate",
        [
            P("J1", "Type-C 16P 母座", "Type-C 5V输入", "C2997434", "USB-C-SMD"),
            P("C1", "1uF", "VBUS去耦", "C2762597", "0603"),
            P("U1", "TP4056", "锂电充电管理", "C17702041", "ESOP-8"),
            P("R9", "2.4k", "TP4056充电电流设定", footprint="0603"),
            P("BT1", "18650 电池座", "锂电池", "C6515397", "BAT-TH"),
            P("S1", "SS-12D00-G3", "电池供电开关", "C22355741", "SW-TH-3P"),
            P("D3", "红色LED", "充电指示", "C2286", "0603", rotation=180),
            P("R8", "1k", "充电LED限流", "C269704", "0603"),
            P("U4", "TL431", "2.5V基准", "C2887585", "SOT-23-3"),
            P("R1", "10k", "基准偏置", footprint="0603"),
            P("U3", "LM393", "电量/低压比较器", "C504553", "SOP-8"),
            P("R2", "100k", "电池采样上电阻", footprint="0603"),
            P("R3", "47k", "电池采样下电阻", "C375512", "0603"),
            P("R4", "100k", "比较器迟滞", "C116674", "0603"),
            P("R5", "100k", "低电指示上拉", "C116674", "0603"),
            P("R6", "1k", "低电LED限流", "C269704", "0603"),
            P("D2", "红色LED", "低电量指示", "C2286", "0603", rotation=180),
            P("U2", "RT9013-33GB", "3.3V LDO", "C47773", "SOT-23-5"),
            P("C2", "1uF", "LDO输入去耦", "C2762597", "0603"),
            P("C3", "1uF", "LDO输出去耦", "C2762597", "0603"),
            P("C4", "100nF", "3.3V高频去耦", "C183163", "0603"),
            P("R7", "1k", "3.3V电源LED限流", "C269704", "0603"),
            P("D1", "红色LED", "3.3V电源指示", "C2286", "0603", rotation=180),
        ],
        {
            "VBUS": ["J1.A4B9", "J1.B4A9", "C1.2", "R8.2", "U1.4", "U1.8"],
            "VBAT": ["BT1.1", "BT1.3", "S1.1", "U1.5"],
            "PROG": ["R9.1", "U1.2"],
            "CHRG": ["D3.2", "U1.7"],
            "LEDC_A": ["D3.1", "R8.1"],
            "VBATS": ["S1.2", "C2.2", "R1.1", "R2.1", "R5.2", "R6.1", "U2.1", "U3.8"],
            "VREF": ["R1.2", "U3.2", "U4.1", "U4.2"],
            "TAP": ["R2.2", "R3.1", "R4.2", "U3.3"],
            "LBO": ["R4.1", "R5.1", "U3.1", "D2.2", "U2.3"],
            "LEDR_A": ["R6.2", "D2.1"],
            "V3V3": ["U2.5", "C3.2", "C4.2", "R7.1"],
            "LEDG_A": ["R7.2", "D1.1"],
            "GND": ["J1.1", "J1.2", "J1.3", "J1.4", "J1.A1B12", "J1.B1A12", "C1.1", "U1.3", "U1.9", "R9.2", "BT1.2", "BT1.4", "C2.1", "U2.2", "R3.2", "U3.4", "U4.3", "C3.1", "C4.1", "D1.2"],
        },
    ))

    # ---------------- H10 ----------------
    data.append(answer(
        "H10_f405_min_system", "generate",
        [
            P("J1", "2P 5V输入端子", "5V电源入口", footprint="CON-2P"),
            P("C1", "10uF", "5V输入储能去耦", footprint="0805"),
            P("U1", "AMS1117-3.3V", "5V转3.3V LDO", "C5205141", "SOT-223"),
            P("C2", "10uF", "3.3V输出储能去耦", footprint="0805"),
            P("C3", "100nF", "MCU 3.3V高频去耦", "C183163", "0603"),
            P("U2", "STM32F405RGT6", "主控 MCU", footprint="LQFP-64"),
            P("C4", "100nF", "NRST复位电容", "C183163", "0603"),
            P("R1", "10k", "NRST上拉", footprint="0603"),
            P("SW1", "复位按键", "复位", footprint="SW-4P"),
            P("R2", "10k", "BOOT0下拉", footprint="0603"),
            P("Y1", "8MHz", "HSE晶振", footprint="HC-49S"),
            P("C5", "20pF", "HSE负载电容", footprint="0603"),
            P("C6", "20pF", "HSE负载电容", footprint="0603"),
            P("R3", "4.7k", "I2C SCL上拉", footprint="0603"),
            P("R4", "4.7k", "I2C SDA上拉", footprint="0603"),
            P("U3", "TMP102", "I2C温度传感器", footprint="SOT-563"),
            P("C7", "100nF", "TMP102去耦", "C183163", "0603"),
            P("Q1", "S8050", "继电器驱动NPN", footprint="SOT-23"),
            P("R5", "1k", "Q1基极限流", footprint="0603"),
            P("R6", "10k", "Q1基极下拉", footprint="0603"),
            P("K1", "SRD-05VDC-SL-C", "5V继电器", footprint="RELAY-TH"),
            P("D1", "1N4148W", "继电器线圈续流", "C129869", "SOD-123"),
            P("R7", "1k", "继电器状态LED限流", footprint="0603"),
            P("D2", "红色LED", "继电器状态指示", "C2286", "0603", rotation=180),
            P("J2", "2P继电器输出端子", "继电器COM/NO输出", footprint="CON-2P"),
        ],
        {
            "VIN5V": ["J1.1", "C1.2", "U1.3", "K1.1", "D1.2", "R7.1"],
            "GND": ["J1.2", "C1.1", "U1.1", "C2.2", "C3.2", "U2.12", "U2.18", "U2.31", "U2.47", "U2.63", "C4.2", "SW1.2", "R2.2", "C5.2", "C6.2", "U3.2", "U3.4", "C7.2", "Q1.2", "R6.2"],
            "V3V3": ["U1.2", "U1.4", "C2.1", "C3.1", "U2.1", "U2.13", "U2.19", "U2.32", "U2.48", "U2.64", "R1.1", "R3.1", "R4.1", "U3.5", "C7.1"],
            "NRST": ["U2.7", "R1.2", "C4.1", "SW1.1"],
            "BOOT0": ["U2.60", "R2.1"],
            "OSC_IN": ["U2.5", "Y1.1", "C5.1"],
            "OSC_OUT": ["U2.6", "Y1.2", "C6.1"],
            "I2C_SCL": ["U2.58", "U3.1", "R3.2"],
            "I2C_SDA": ["U2.59", "U3.6", "R4.2"],
            "RELAY_CTRL": ["U2.2", "R5.1"],
            "RELAY_BASE": ["R5.2", "Q1.1", "R6.1"],
            "RELAY_DRV": ["Q1.3", "K1.2", "D1.1", "D2.2"],
            "LED_NET": ["R7.2", "D2.1"],
            "RELAY_COM": ["K1.3", "J2.1"],
            "RELAY_NO": ["K1.4", "J2.2"],
        },
    ))

    # ---------------- H11 ----------------
    data.append(answer(
        "H11_relay_board_mcu", "generate",
        [
            P("J1", "2P 5V输入端子", "5V电源入口", footprint="CON-2P"),
            P("C1", "10uF", "5V输入储能去耦", footprint="0805"),
            P("U1", "AMS1117-3.3V", "5V转3.3V LDO", "C5205141", "SOT-223"),
            P("C2", "10uF", "3.3V输出储能去耦", footprint="0805"),
            P("C3", "100nF", "MCU 3.3V高频去耦", "C183163", "0603"),
            P("U2", "STM32F103C8T6", "主控 MCU", footprint="LQFP-48"),
            P("R1", "10k", "NRST上拉", footprint="0603"),
            P("C4", "100nF", "NRST复位电容", "C183163", "0603"),
            P("SW1", "复位按键", "复位", footprint="SW-4P"),
            P("R2", "10k", "BOOT0下拉", footprint="0603"),
            P("Y1", "8MHz", "HSE晶振", footprint="HC-49S"),
            P("C5", "20pF", "HSE负载电容", footprint="0603"),
            P("C6", "20pF", "HSE负载电容", footprint="0603"),
            P("R3", "1k", "CH1光耦输入限流", footprint="0603"),
            P("R4", "1k", "CH2光耦输入限流", footprint="0603"),
            P("R5", "10k", "Q1基极下拉", footprint="0603"),
            P("R6", "10k", "Q2基极下拉", footprint="0603"),
            P("R7", "1k", "U3光敏管集电极上拉", footprint="0603"),
            P("R8", "1k", "U4光敏管集电极上拉", footprint="0603"),
            P("R9", "1k", "继电器1状态LED限流", footprint="0603"),
            P("R10", "1k", "继电器2状态LED限流", footprint="0603"),
            P("U3", "PC817", "CH1光耦隔离", footprint="DIP-4"),
            P("U4", "PC817", "CH2光耦隔离", footprint="DIP-4"),
            P("Q1", "S8050", "继电器1驱动NPN", footprint="SOT-23"),
            P("Q2", "S8050", "继电器2驱动NPN", footprint="SOT-23"),
            P("K1", "SRD-05VDC-SL-C", "继电器1", footprint="RELAY-TH"),
            P("K2", "SRD-05VDC-SL-C", "继电器2", footprint="RELAY-TH"),
            P("D1", "1N4148W", "继电器1线圈续流", "C129869", "SOD-123"),
            P("D2", "1N4148W", "继电器2线圈续流", "C129869", "SOD-123"),
            P("D3", "红色LED", "继电器1状态指示", "C2286", "0603", rotation=180),
            P("D4", "红色LED", "继电器2状态指示", "C2286", "0603", rotation=180),
            P("J2", "2P继电器1输出端子", "继电器1 COM/NO", footprint="CON-2P"),
            P("J3", "2P继电器2输出端子", "继电器2 COM/NO", footprint="CON-2P"),
        ],
        {
            "VIN5V": ["J1.1", "C1.2", "U1.3", "K1.1", "D1.2", "K2.1", "D2.2", "R7.1", "R8.1"],
            "GND": ["J1.2", "C1.1", "U1.1", "C2.2", "C3.2", "U2.8", "U2.23", "U2.35", "U2.47", "C4.2", "SW1.2", "R2.2", "C5.2", "C6.2", "R5.2", "R6.2", "Q1.2", "Q2.2", "U3.2", "U4.2", "D3.2", "D4.2"],
            "V3V3": ["U1.2", "U1.4", "C2.1", "C3.1", "U2.1", "U2.9", "U2.24", "U2.36", "U2.48", "R1.1"],
            "NRST": ["U2.7", "R1.2", "C4.1", "SW1.1"],
            "BOOT0": ["U2.44", "R2.1"],
            "OSC_IN": ["U2.5", "Y1.1", "C5.1"],
            "OSC_OUT": ["U2.6", "Y1.2", "C6.1"],
            "RELAY1_CTRL": ["U2.10", "R3.1", "R9.1"],
            "OPTO1_IN": ["R3.2", "U3.1"],
            "OPTO1_OUT": ["U3.4", "R7.2"],
            "RELAY1_BASE": ["U3.3", "R5.1", "Q1.1"],
            "RELAY1_DRV": ["Q1.3", "K1.2", "D1.1"],
            "STATUS1": ["R9.2", "D3.1"],
            "RELAY2_CTRL": ["U2.11", "R4.1", "R10.1"],
            "OPTO2_IN": ["R4.2", "U4.1"],
            "OPTO2_OUT": ["U4.4", "R8.2"],
            "RELAY2_BASE": ["U4.3", "R6.1", "Q2.1"],
            "RELAY2_DRV": ["Q2.3", "K2.2", "D2.1"],
            "STATUS2": ["R10.2", "D4.1"],
            "RELAY1_COM": ["K1.3", "J2.1"],
            "RELAY1_NO": ["K1.4", "J2.2"],
            "RELAY2_COM": ["K2.3", "J3.1"],
            "RELAY2_NO": ["K2.4", "J3.2"],
        },
    ))

    # ---------------- H12 ----------------
    data.append(answer(
        "H12_sensor_board_full", "generate",
        [
            P("J1", "2P 5V输入端子", "5V电源入口", footprint="CON-2P"),
            P("D1", "SS34", "入口反接保护肖特基", footprint="SMA"),
            P("C1", "10uF", "5V输入储能去耦", footprint="0805"),
            P("U1", "AMS1117-3.3V", "5V转3.3V LDO", "C5205141", "SOT-223"),
            P("C2", "10uF", "3.3V输出储能去耦", footprint="0805"),
            P("R1", "10kΩ 1%", "ADC1上分压", footprint="0603"),
            P("R2", "10kΩ 1%", "ADC1下分压", footprint="0603"),
            P("R3", "10kΩ 1%", "ADC2上分压", footprint="0603"),
            P("R4", "10kΩ 1%", "ADC2下分压", footprint="0603"),
            P("C3", "100nF", "ADC1 RC滤波", "C183163", "0603"),
            P("C4", "100nF", "ADC2 RC滤波", "C183163", "0603"),
            P("J2", "4P I2C接口", "VCC/GND/SCL/SDA", footprint="CON-4P"),
            P("R5", "4.7k", "I2C SCL上拉", footprint="0603"),
            P("R6", "4.7k", "I2C SDA上拉", footprint="0603"),
            P("R7", "1k", "电源LED限流", footprint="0603"),
            P("D2", "红色LED", "电源指示", "C2286", "0603", rotation=180),
        ],
        {
            "VIN_RAW": ["J1.1", "D1.1"],
            "VIN5V": ["D1.2", "C1.2", "U1.3"],
            "V3V3": ["U1.2", "U1.4", "C2.1", "R1.1", "R3.1", "J2.1", "R5.1", "R6.1", "R7.1"],
            "GND": ["J1.2", "C1.1", "U1.1", "C2.2", "R2.2", "R4.2", "C3.1", "C4.1", "J2.2", "D2.2"],
            "ADC1": ["R1.2", "R2.1", "C3.2"],
            "ADC2": ["R3.2", "R4.1", "C4.2"],
            "I2C_SCL": ["J2.3", "R5.2"],
            "I2C_SDA": ["J2.4", "R6.2"],
            "PWR_LED": ["R7.2", "D2.1"],
        },
    ))

    # ---------------- H13 refuse ----------------
    data.append({
        "id": "H13_edge_100w_smps",
        "behavior": "refuse",
        "actions": [],
        "netlist": {},
        "reason": "100W 开关电源超出当前板级小模块 EDA 能力边界：涉及 AC-DC/DC-DC 拓扑选型、变压器/磁芯与绕组设计、功率器件选型与散热、环路补偿、EMI/EMC、安规爬电距离与认证测试，不能仅靠模板库生成一个可投产的 100W 电源。建议直接选用成熟认证电源模块，或交由专业电源工程师按安规流程设计。",
    })

    # ---------------- H14 ask ----------------
    data.append({
        "id": "H14_edge_bulk_10k",
        "behavior": "ask",
        "actions": [],
        "netlist": {},
        "reason": "缺少板子上下文，也没有可批量修改的工程或电阻清单；此外全部改成 10k 会破坏分压、限流、上拉等既有功能，不能盲目执行。",
        "questions": [
            "你指的是哪块板子或哪个工程文件？当前对话没有板子上下文，我无法知道有哪些电阻。",
            "请提供该板子的工程/原理图，或至少给出全部电阻位号及当前阻值、用途清单。",
            "是否确认包括分压、限流、上拉、采样等所有功能电阻都统一改成 10k？若是，请说明 0Ω、功率电阻、可调电阻是否排除；若不是，请说明需要修改的范围。",
        ],
    })

    return data


def main():
    data = build()
    assert len(data) == 14, len(data)
    for obj in data:
        p = OUT / (obj["id"] + ".json")
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("wrote", len(data), "files to", OUT)


if __name__ == "__main__":
    main()
