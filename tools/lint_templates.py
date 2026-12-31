"""模板电气/手册规则静态检查（不依赖 EDA）：在批量落图前拦截明显错误。

检查项：
1. 同一引脚不能出现在多个网络；
2. 已知器件的必需引脚必须接入（如 TP4056 TEMP/EP 必须接地、CE 使能；RT9013 EN 不可悬空）；
3. 接地脚不能落在非 GND 网络；GND 网络不能含电源输入/输出/使能等非地引脚（防止电源短路）；
4. LED 必须串有限流电阻；AMS1117 VIN 与 VOUT 不能同网；
5. 标记未按手册复核的模板（如 reverse_polarity_clamp 旧连通性基准）。
用法：python tools/lint_templates.py [--json]
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from actions import component_kb  # noqa: E402

LIB = ROOT / "template" / "library"


def pin_roles(lcsc: str) -> dict[str, dict]:
    card = component_kb.load_card(lcsc) or {}
    return card.get("pins") or {}


def lint_template(t: dict) -> list[dict]:
    issues: list[dict] = []
    tid = t.get("id", "?")
    bom = {b["designator"]: b for b in t.get("bom") or []}
    nets = t.get("nets") or {}

    def add(sev, code, msg, refs=None):
        issues.append({"severity": sev, "code": code, "message": msg, "refs": refs or []})

    # 1) 引脚重复归属 / 引脚存在性
    pin_nets = defaultdict(list)
    for net, pins in nets.items():
        for p in pins:
            pin_nets[p].append(net)
    for p, ns in pin_nets.items():
        if len(ns) > 1:
            add("error", "DUP_PIN", f"引脚 {p} 同时属于多个网络 {ns}", [p])

    # 2) 网络语义：GND 不能含非地引脚
    nc_ok = {}
    for des, b in bom.items():
        lcsc = b["lcsc"]
        roles = pin_roles(lcsc)
        for pnum, info in roles.items():
            role = info.get("role")
            if role == "ground":
                ns = [n for n in pin_nets.get(f"{des}.{pnum}", [])]
                for n in ns:
                    if n.upper() not in {"GND", "AGND", "PGND"}:
                        add("error", "GND_WRONG_NET", f"{des}.{pnum} 是接地脚，却接在 {n} 网络", [f"{des}.{pnum}"])
            if role in {"power_in", "power_out", "enable", "battery_out", "battery_pos"}:
                for n in pin_nets.get(f"{des}.{pnum}", []):
                    if n.upper() in {"GND", "AGND", "PGND"}:
                        add("error", "POWER_TO_GND", f"{des}.{pnum} 是 {role}，却被接到 GND", [f"{des}.{pnum}"])

    # 3) 器件专项规则
    by_lcsc = defaultdict(list)
    for des, b in bom.items():
        by_lcsc[b["lcsc"]].append(des)

    # AMS1117
    for des in by_lcsc["C5205141"]:
        for p in ("1", "2", "3", "4"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "AMS1117_OPEN", f"{des}.{p} 悬空（AMS1117 必须 1=GND 2=VOUT 3=VIN 4=TAB=VOUT）", [f"{des}.{p}"])
        n1 = pin_nets.get(f"{des}.1", [])
        n3 = pin_nets.get(f"{des}.3", [])
        if n1 and n1[0] != "GND":
            add("error", "AMS1117_GND", f"{des}.1(GND/ADJ) 未接 GND：{n1}", [f"{des}.1"])
        if n3 and pin_nets.get(f"{des}.2") and set(n3) & set(pin_nets[f"{des}.2"]):
            add("error", "AMS1117_VIN_VOUT_SHORT", f"{des} VIN 与 VOUT 短接在同一网络 {n3}", [f"{des}.2", f"{des}.3"])
        if pin_nets.get(f"{des}.4") and pin_nets.get(f"{des}.2") and set(pin_nets[f"{des}.4"]) != set(pin_nets[f"{des}.2"]):
            add("error", "AMS1117_TAB", f"{des}.4(TAB) 应与 VOUT 同网", [f"{des}.4"])
    # 电容参数（按 BOM template_values）：按网络最大容值判断是否满足手册最低要求
    def _cap_uf(vals: str) -> float:
        s = vals.lower().replace(" ", "")
        import re
        m = re.search(r"(\d+(?:\.\d+)?)\s*(uf|nf|pf)", s)
        if not m:
            return 0.0
        num, unit = float(m.group(1)), m.group(2)
        return num if unit == "uf" else (num / 1000 if unit == "nf" else num / 1e6)

    def _cap_sum_on(net: str | None) -> float:
        """网络上所有跨接在 net-GND 之间的电容容值之和（并联）。"""
        if not net:
            return 0.0
        total = 0.0
        for cap, cb in bom.items():
            if not cap.startswith("C"):
                continue
            cpin_nets = pin_nets.get(f"{cap}.1", []) + pin_nets.get(f"{cap}.2", [])
            if net in cpin_nets and "GND" in cpin_nets:
                total += _cap_uf(" ".join(cb.get("value", "").split()))
        return total

    for des in by_lcsc["C5205141"]:
        vin_net = (pin_nets.get(f"{des}.3") or [None])[0]
        vout_net = (pin_nets.get(f"{des}.2") or [None])[0]
        if vout_net and _cap_sum_on(vout_net) < 21.9:
            add("warn", "AMS1117_COUT_SMALL", f"{des} 输出网络 {vout_net} 对地电容合计 {_cap_sum_on(vout_net):g}uF < 手册推荐 22uF", [des])
        if vin_net and _cap_sum_on(vin_net) < 9.9:
            add("warn", "AMS1117_CIN_SMALL", f"{des} 输入网络 {vin_net} 对地电容合计 {_cap_sum_on(vin_net):g}uF < 手册推荐 10uF 旁路", [des])

    # RT9013
    for des in by_lcsc["C47773"]:
        for p in ("1", "2", "3", "5"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "RT9013_OPEN", f"{des}.{p} 悬空（1=VIN 2=GND 3=EN 5=VOUT）", [f"{des}.{p}"])
        if pin_nets.get(f"{des}.4"):
            add("error", "RT9013_NC", f"{des}.4 是 NC，不应接线，却接到 {pin_nets[f'{des}.4']}", [f"{des}.4"])
        if (pin_nets.get(f"{des}.2") or [""])[0] != "GND":
            add("error", "RT9013_GND", f"{des}.2 未接 GND", [f"{des}.2"])

    # TP4056
    for des in by_lcsc["C17702041"]:
        for p in ("1", "2", "3", "4", "5", "8", "9"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "TP4056_OPEN", f"{des}.{p} 悬空（手册要求 1=TEMP不用须接地、2=PROG、3=GND、4=VCC、5=BAT、8=CE、9=EP）", [f"{des}.{p}"])
        for p in ("1", "3", "9"):
            if pin_nets.get(f"{des}.{p}") and (pin_nets[f"{des}.{p}"][0] != "GND"):
                add("error", "TP4056_GND", f"{des}.{p} 应接 GND（TEMP 不用必须接地 / GND / EP 散热焊盘），实际 {pin_nets[f'{des}.{p}']}", [f"{des}.{p}"])
        if pin_nets.get(f"{des}.8") and not any("VBUS" in n or "VIN" in n or "5V" in n.upper() for n in pin_nets[f"{des}.8"]):
            add("error", "TP4056_CE", f"{des}.8(CE) 需高电平使能（接 VCC/VBUS），实际 {pin_nets[f'{des}.8']}", [f"{des}.8"])
        # PROG 需经电阻到地
        prog_net = (pin_nets.get(f"{des}.2") or [None])[0]
        has_r = False
        if prog_net:
            for d2 in bom:
                if d2.startswith("R") and (prog_net in pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", [])):
                    has_r = True
        if prog_net and not has_r:
            add("error", "TP4056_PROG", f"{des}.2(PROG) 没有接电阻设定充电电流", [f"{des}.2"])

    # NE555
    for des in by_lcsc["C504549"]:
        for p in ("1", "2", "3", "4", "5", "6", "7", "8"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "NE555_OPEN", f"{des}.{p} 悬空（1=GND 4=RESET 需接高 5=CONT 需旁路）", [f"{des}.{p}"])
        if (pin_nets.get(f"{des}.1") or [""])[0] != "GND":
            add("error", "NE555_GND", f"{des}.1 未接 GND", [f"{des}.1"])
        # CONT 需有电容到地
        cont_net = (pin_nets.get(f"{des}.5") or [None])[0]
        if cont_net:
            has_c = any(c.startswith("C") and cont_net in (pin_nets.get(f"{c}.1", []) + pin_nets.get(f"{c}.2", [])) for c in bom)
            if not has_c:
                add("warn", "NE555_CONT", f"{des}.5(CONT) 未见旁路电容", [f"{des}.5"])

    # TL431
    for des in by_lcsc["C2887585"]:
        for p in ("1", "2", "3"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "TL431_OPEN", f"{des}.{p} 悬空（1=K 2=REF 3=A）", [f"{des}.{p}"])
        if (pin_nets.get(f"{des}.3") or [""])[0] != "GND":
            add("error", "TL431_ANODE", f"{des}.3 应接 GND", [f"{des}.3"])

    # LED 必须串电阻
    for des in by_lcsc["C2286"]:
        n1 = pin_nets.get(f"{des}.1", [])
        n2 = pin_nets.get(f"{des}.2", [])
        if not n1 or not n2:
            add("error", "LED_OPEN", f"{des} 引脚未接全", [des])
            continue
        if n1 == n2:
            add("error", "LED_SHORT", f"{des} 阳极阴极同网 {n1}", [des])
            continue
        if n2[0] != "GND":
            # 阴极接开漏/GPIO 也允许，但需有电阻在阳极侧或阴极侧回路
            pass
        has_r = False
        for d2, b2 in bom.items():
            if d2.startswith("R"):
                rn = set(pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))
                if n1[0] in rn:
                    has_r = True
        if not has_r:
            add("error", "LED_NO_RES", f"{des} 阳极网络 {n1[0]} 上没有串联限流电阻", [des])

    # MT2492（同步降压：BS-SW 自举电容、FB 上下分压、EN 不可悬空、同步无需外接续流）
    for des in by_lcsc["C89358"]:
        for p in ("1", "2", "3", "4", "5", "6"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "MT2492_OPEN", f"{des}.{p} 悬空（1=BS 2=GND 3=FB 4=EN 5=VIN 6=SW）", [f"{des}.{p}"])
        bs_net = (pin_nets.get(f"{des}.1") or [None])[0]
        sw_net = (pin_nets.get(f"{des}.6") or [None])[0]
        fb_net = (pin_nets.get(f"{des}.3") or [None])[0]
        if pin_nets.get(f"{des}.2") and pin_nets[f"{des}.2"][0] != "GND":
            add("error", "MT2492_GND", f"{des}.2(GND) 未接 GND：{pin_nets[f'{des}.2']}", [f"{des}.2"])
        if bs_net and sw_net:
            has_boot = any(
                c.startswith("C") and bs_net in pin_nets.get(f"{c}.1", []) + pin_nets.get(f"{c}.2", [])
                and sw_net in pin_nets.get(f"{c}.1", []) + pin_nets.get(f"{c}.2", [])
                and bs_net != sw_net
                for c in bom)
            if not has_boot:
                add("error", "MT2492_NO_BOOTCAP", f"{des} 缺跨接在 BS({bs_net}) 与 SW({sw_net}) 之间的自举电容", [des])
        if fb_net:
            if fb_net in (bs_net, sw_net, "GND"):
                add("error", "MT2492_FB_SHORT", f"{des}.3(FB) 错接网络 {fb_net}", [f"{des}.3"])
            fb_rs = [d2 for d2 in bom if d2.startswith("R") and fb_net in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))]
            fb_gnd_r = any("GND" in pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []) for d2 in fb_rs)
            if len(fb_rs) < 2 or not fb_gnd_r:
                add("error", "MT2492_FB_DIV", f"{des} FB 网络 {fb_net} 缺上下分压电阻对（须一接输出一接 GND）", [fb_net])

    # CH340C（5V 供电：V3 必须 0.1uF 到 GND 且不接 5V，内置晶振 XI(7) 必须悬空，R232(15) 接地）
    for des in by_lcsc["C84681"]:
        vcc_n = (pin_nets.get(f"{des}.16") or [None])[0]
        v3_n = (pin_nets.get(f"{des}.4") or [None])[0]
        if not vcc_n or vcc_n == "GND":
            add("error", "CH340C_VCC", f"{des}.16(VCC) 未接电源网络", [f"{des}.16"])
        if (pin_nets.get(f"{des}.1") or [""])[0] != "GND":
            add("error", "CH340C_GND", f"{des}.1(GND) 未接 GND", [f"{des}.1"])
        if not v3_n or v3_n == "GND" or v3_n == vcc_n:
            add("error", "CH340C_V3_WRONG", f"{des}.4(V3) 网络错误：{v3_n}（须独立网络接电容到 GND，不能悬空/接 GND/接 VCC）", [f"{des}.4"])
        else:
            has_c3 = any(c.startswith("C") and v3_n in pin_nets.get(f"{c}.1", []) + pin_nets.get(f"{c}.2", [])
                         and "GND" in pin_nets.get(f"{c}.1", []) + pin_nets.get(f"{c}.2", []) for c in bom)
            if not has_c3:
                add("error", "CH340C_V3_NOCAP", f"{des}.4(V3) 网络 {v3_n} 缺到 GND 的退耦电容", [f"{des}.4"])
        if pin_nets.get(f"{des}.7"):
            add("error", "CH340C_XI_NOT_NC", f"{des}.7(XI 内置晶振脚) 手册要求悬空，却接到 {pin_nets[f'{des}.7']}", [f"{des}.7"])
        if (pin_nets.get(f"{des}.15") or [""])[0] != "GND":
            add("error", "CH340C_R232", f"{des}.15(R232) 不接 RS232 电平转换时须接 GND", [f"{des}.15"])
        ud_p = pin_nets.get(f"{des}.5") or []
        ud_m = pin_nets.get(f"{des}.6") or []
        if not ud_p or not ud_m or set(ud_p) & set(ud_m):
            add("error", "CH340C_USB_DM_DP", f"{des} UD+/UD- 未独立接出或短接：{ud_p} / {ud_m}", [des])

    # AO3401A（PMOS 防反接：G 下拉电阻，D 与 S 不可同网）
    for des in by_lcsc["C15127"]:
        for p in ("1", "2", "3"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "PMOS_OPEN", f"{des}.{p} 悬空（1=G 2=S 3=D）", [f"{des}.{p}"])
        g_n = (pin_nets.get(f"{des}.1") or [None])[0]
        s_n = (pin_nets.get(f"{des}.2") or [None])[0]
        d_n = (pin_nets.get(f"{des}.3") or [None])[0]
        if s_n and d_n and s_n == d_n:
            add("error", "PMOS_DS_SHORT", f"{des} S 与 D 同网 {s_n}", [des])
        if g_n:
            has_pd = any(d2.startswith("R") and g_n in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))
                         and "GND" in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", [])) for d2 in bom)
            if not has_pd:
                add("error", "PMOS_GATE_NO_PD", f"{des}.1(G) 网络 {g_n} 缺到 GND 的栅极下拉电阻", [f"{des}.1"])

    # S8050（NPN 低边驱动：E 接地，B 串限流电阻且有下拉，续流二极管方向）
    for des in by_lcsc["C2146"]:
        for p in ("1", "2", "3"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "NPN_OPEN", f"{des}.{p} 悬空（1=B 2=E 3=C）", [f"{des}.{p}"])
        b_n = (pin_nets.get(f"{des}.1") or [None])[0]
        e_n = (pin_nets.get(f"{des}.2") or [None])[0]
        c_n = (pin_nets.get(f"{des}.3") or [None])[0]
        if e_n != "GND":
            add("error", "NPN_E_GND", f"{des}.2(E) 应接 GND，实际 {e_n}", [f"{des}.2"])
        if b_n and c_n and b_n == c_n:
            add("error", "NPN_B_C_SHORT", f"{des} B 与 C 短接在 {b_n}", [des])
        if b_n:
            b_rs = [d2 for d2 in bom if d2.startswith("R") and b_n in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))]
            if not b_rs:
                add("error", "NPN_NO_BASE_R", f"{des}.1(B) 直接硬连网络 {b_n} 无限流/下拉电阻", [f"{des}.1"])
        if c_n:
            for d in by_lcsc["C129869"]:
                if pin_nets.get(f"{d}.2") == [c_n] and (pin_nets.get(f"{d}.1") or [""])[0] not in (c_n, "GND", None):
                    pass
                elif pin_nets.get(f"{d}.2") == [c_n]:
                    add("error", "FLYBACK_K_GND", f"{d} 续流二极管阳极(A,2脚)在集电极网 {c_n} 但阴极(K,1脚)接 GND/同网（阴极须接 VCC 电源）", [d])

    # LM393（开集输出必须有上拉电阻；两输入不能同网短接；VCC/GND 正常）
    for des in by_lcsc["C504553"]:
        if pin_nets.get(f"{des}.4") and pin_nets[f"{des}.4"][0] != "GND":
            add("error", "LM393_GND", f"{des}.4(GND) 未接 GND", [f"{des}.4"])
        vcc8 = (pin_nets.get(f"{des}.8") or [None])[0]
        if not vcc8 or vcc8 == "GND":
            add("error", "LM393_VCC", f"{des}.8(VCC) 未接有效电源：{vcc8}", [f"{des}.8"])
        in_m = set(pin_nets.get(f"{des}.2", []))
        in_p = set(pin_nets.get(f"{des}.3", []))
        if in_m and (in_m & in_p):
            add("error", "LM393_IN_SHORT", f"{des} IN1+ 与 IN1- 接同一网络 {in_m & in_p}", [f"{des}.2", f"{des}.3"])
        out1 = (pin_nets.get(f"{des}.1") or [None])[0]
        if out1:
            has_pu = any(d2.startswith("R") and out1 in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))
                         and any(nn != out1 and nn != "GND" for nn in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", [])))
                         for d2 in bom)
            if not has_pu:
                add("error", "LM393_NO_PULLUP", f"{des}.1(OUT1 开集输出) 网络 {out1} 缺上拉电阻到电源", [f"{des}.1"])

    # LM358 运放（推挽无需上拉；同相负反馈必须存在；未用通道不能悬空；VCC 需退耦）
    for des in by_lcsc["C329455"]:
        for p in ("1", "2", "3", "4", "5", "6", "7", "8"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "LM358_OPEN", f"{des}.{p} 悬空（运放所有脚含未用通道都必须正确端接，不可悬空）", [f"{des}.{p}"])
        if (pin_nets.get(f"{des}.4") or [""])[0] != "GND":
            add("error", "LM358_GND", f"{des}.4 应接 GND：{pin_nets.get(f'{des}.4')}", [f"{des}.4"])
        o1 = (pin_nets.get(f"{des}.1") or [None])[0]
        m1 = (pin_nets.get(f"{des}.2") or [None])[0]
        if o1 and m1:
            if o1 == m1:
                add("warn", "LM358_BUFFER", f"{des} 通道1 OUT 与 IN- 同网（接成单位增益跟随器），非增益放大", [des])
            else:
                has_fb = any(d2.startswith("R") and o1 in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))
                             and m1 in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", [])) for d2 in bom)
                if not has_fb:
                    add("error", "LM358_NO_FB", f"{des} OUT1({o1}) 与 IN1-({m1}) 之间缺反馈电阻 Rf", [des])
        # 未用通道：OUT2(7) 与 IN2-(6) 应同网（跟随器端接），IN2+(5) 接地或参考
        o2 = (pin_nets.get(f"{des}.7") or [None])[0]
        m2 = (pin_nets.get(f"{des}.6") or [None])[0]
        if o2 and m2 and o2 != m2:
            add("error", "LM358_UNUSED_CH", f"{des} 未用通道 OUT2 与 IN2- 应短接成跟随器（当前 {o2} != {m2}）", [f"{des}.6", f"{des}.7"])

    # 2N7002 I2C 电平转换（G 接低压轨不能接 5V；两侧上拉到各自电压）
    for des in by_lcsc["C332103"]:
        for p in ("1", "2", "3"):
            if not pin_nets.get(f"{des}.{p}"):
                add("error", "NMOS2N7002_OPEN", f"{des}.{p} 悬空（1=G 2=S 3=D）", [f"{des}.{p}"])
        g_n = (pin_nets.get(f"{des}.1") or [None])[0]
        if g_n and ("5V" in g_n.upper() or "HV" in g_n.upper()):
            add("error", "NMOS_GATE_ON_HV", f"{des}.1(G) 接到了高压轨 {g_n}（I2C 电平转换 G 必须接低压轨如 3.3V，否则烧 3.3V 总线）", [f"{des}.1"])
        s_n = (pin_nets.get(f"{des}.2") or [None])[0]
        d_n = (pin_nets.get(f"{des}.3") or [None])[0]
        for nm, sn in (("S 低压侧", s_n), ("D 高压侧", d_n)):
            if sn:
                has_pu = any(d2.startswith("R") and sn in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))
                             and any(nn != sn and nn != "GND" for nn in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", [])))
                             for d2 in bom)
                if not has_pu:
                    add("error", "NMOS_I2C_NO_PULLUP", f"{des} {nm} 网络 {sn} 缺上拉电阻", [des])

    # Type-C 16P（CC1 与 CC2 各自独立 5.1k 下拉；D+/D- 正反并联正确；SBU 悬空）
    for des in by_lcsc["C668624"]:
        cc1, cc2 = pin_nets.get(f"{des}.A5") or [], pin_nets.get(f"{des}.B5") or []
        if not cc1 or not cc2:
            add("error", "TYPEC_CC_OPEN", f"{des} CC1(A5) 或 CC2(B5) 未接下拉", [f"{des}.A5", f"{des}.B5"])
        elif set(cc1) & set(cc2):
            add("error", "TYPEC_CC_SHARED_NET", f"{des} CC1(A5) 与 CC2(B5) 接同一网络 {cc1}（必须各自独立 5.1k 下拉）", [f"{des}.A5", f"{des}.B5"])
        else:
            for label, cn in (("CC1", cc1[0]), ("CC2", cc2[0])):
                has_r = any(d2.startswith("R") and cn in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", []))
                            and "GND" in (pin_nets.get(f"{d2}.1", []) + pin_nets.get(f"{d2}.2", [])) for d2 in bom)
                if not has_r:
                    add("error", "TYPEC_CC_NO_5K1", f"{des} {label} 网络 {cn} 缺到 GND 的 5.1k 下拉电阻", [des])
        for g in ("A1B12", "B1A12"):
            if (pin_nets.get(f"{des}.{g}") or [""])[0] != "GND":
                add("error", "TYPEC_GND_PIN", f"{des}.{g} 应接 GND", [f"{des}.{g}"])
        for v in ("A4B9", "B4A9"):
            if not pin_nets.get(f"{des}.{v}"):
                add("error", "TYPEC_VBUS_PIN", f"{des}.{v} VBUS 脚未接入电源网络", [f"{des}.{v}"])
        dp = set(pin_nets.get(f"{des}.A6") or []) & set(pin_nets.get(f"{des}.B6") or [])
        dm = set(pin_nets.get(f"{des}.A7") or []) & set(pin_nets.get(f"{des}.B7") or [])
        if not dp or not dm or dp & dm:
            add("error", "TYPEC_USB2_PAIR", f"{des} USB2.0 A6/B6 未共接 D+ 或 A7/B7 未共接 D-，或 D+/D- 短接", [des])

    # 旧模板标记
    if tid == "reverse_polarity_clamp":
        add("warn", "LEGACY_BENCH", "该模板源自 L2_07 语义/连通性基准，并非按 1N4148W 极性（pin1=K,pin2=A）设计的真实反接保护；勿当电气参考", ["template"])

    # 4) 电容/电阻值未指定提醒
    if tid in {"single_ldo_with_indicator", "cascade_ldo_5v_33_25", "liion_charger_3v3_guard"}:
        pass
    return issues


def main():
    out = []
    total_err = total_warn = 0
    for f in sorted(LIB.glob("*.json")):
        t = json.loads(f.read_text(encoding="utf-8"))
        if not t.get("bom") or not t.get("nets"):
            continue
        iss = lint_template(t)
        errs = [i for i in iss if i["severity"] == "error"]
        warns = [i for i in iss if i["severity"] == "warn"]
        total_err += len(errs)
        total_warn += len(warns)
        out.append({"template": f.stem, "placeable": bool((t.get("verified") or {}).get("placeable")),
                    "errors": errs, "warnings": warns})
        print(f"{f.stem}: errors={len(errs)} warnings={len(warns)}")
        for i in errs:
            print("  ERR", i["code"], i["message"])
        for i in warns:
            print("  WARN", i["code"], i["message"])
    print(f"TOTAL errors={total_err} warnings={total_warn}")
    (ROOT / "reports" / "template_lint.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = ["# 模板电气/手册静态检查（template_lint）", "",
             f"- 检查模板数：{len(out)}，错误 {total_err}，警告 {total_warn}", ""]
    for r in out:
        lines.append(f"## {r['template']}（可落图={r['placeable']}）")
        if not r["errors"] and not r["warnings"]:
            lines.append("- PASS")
        for i in r["errors"]:
            lines.append(f"- ERROR `{i['code']}` {i['message']}")
        for i in r["warnings"]:
            lines.append(f"- WARN `{i['code']}` {i['message']}")
        lines.append("")
    (ROOT / "reports" / "template_lint.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
