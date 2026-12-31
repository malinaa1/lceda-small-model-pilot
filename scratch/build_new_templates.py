"""离线生成 6 块手册化新模板（不触碰 EDA）：
  dcdc_buck_mt2492_3v3 / usb_uart_ch340c_5v / pmos_reverse_protection /
  npn_lowside_driver_5v / lm393_low_batt_alarm / tl431_vref_2v5

所有步骤统一使用 attach_port 命名端口范式（已被 ldo_en 16/16、breath 43/43 证明高可靠），
并内置「全网段轴对齐线段相交 + 他引脚点位排除 + 端口点去重」碰撞规划器，保证任何两个不同网络的
L 形引线在画布几何上绝不相交（画板前先在数学上消除引线短路，再靠 executor 写后回读兜底）。

前置：先在桌面 EDA 跑 scratch/probe_new_symbols.py 生成 data/probed_pin_offsets.json。
"""
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import component_kb, pin_table  # noqa: E402
from template import binder  # noqa: E402

PROBED_P = ROOT / "data" / "probed_pin_offsets.json"

LIB = ROOT / "template" / "library"


def offsets_for(lcsc: str, probed: dict) -> dict[str, tuple[int, int]]:
    if lcsc in probed and probed[lcsc].get("offsets"):
        return {str(k): tuple(v) for k, v in probed[lcsc]["offsets"].items()}
    if pin_table.has_part(lcsc):
        return dict(pin_table.PART_PINS[lcsc])
    raise KeyError(f"缺少料号 {lcsc} 的引脚偏移（请先 probe）")


def seg_touch(a1, a2, b1, b2) -> bool:
    """轴对齐闭线段是否相交或重叠（哪怕只碰一点也算短路）。"""
    (x1, y1), (x2, y2) = a1, a2
    (u1, v1), (u2, v2) = b1, b2
    a_h = (y1 == y2)
    b_h = (v1 == v2)
    if a_h and b_h:
        return y1 == v1 and max(min(x1, x2), min(u1, u2)) <= min(max(x1, x2), max(u1, u2))
    if (not a_h) and (not b_h):
        return x1 == u1 and max(min(y1, y2), min(v1, v2)) <= min(max(y1, y2), max(v1, v2))
    # 一横一竖
    if a_h:
        hx1, hx2, hy = min(x1, x2), max(x1, x2), y1
        vx, vy1, vy2 = u1, min(v1, v2), max(v1, v2)
    else:
        vx, vy1, vy2 = x1, min(y1, y2), max(y1, y2)
        hx1, hx2, hy = min(u1, u2), max(u1, u2), v1
    return hx1 <= vx <= hx2 and vy1 <= hy <= vy2


def pt_on_seg(pt, a1, a2, margin: int = 2) -> bool:
    (x, y), (x1, y1), (x2, y2) = pt, a1, a2
    if y1 == y2:
        return abs(y - y1) <= margin and min(x1, x2) - margin <= x <= max(x1, x2) + margin
    return abs(x - x1) <= margin and min(y1, y2) - margin <= y <= max(y1, y2) + margin


def lead_geom(x, y, side, off):
    if side == "left":
        px, py = x - 40, y + off
        return [[(x, y), (x - 40, y)], [(x - 40, y), (x - 40, y + off)]], (px, py)
    if side == "right":
        px, py = x + 40, y + off
        return [[(x, y), (x + 40, y)], [(x + 40, y), (x + 40, y + off)]], (px, py)
    if side in ("bottom", "down"):
        px, py = x + off, y - 40
        return [[(x, y), (x, y - 40)], [(x, y - 40), (x + off, y - 40)]], (px, py)
    px, py = x + off, y + 40
    return [[(x, y), (x, y + 40)], [(x, y + 40), (x + off, y + 40)]], (px, py)


def plan_attach_ports(places: list[dict], lcsc_of: dict, pin_net: dict[tuple[str, str], str], probed: dict):
    """为 pin_net 里的每个 (des, pin) 生成无碰撞 attach_port 步骤（回溯搜索，非贪心死路）。"""
    all_pins = {}  # key -> (x, y, side)
    for p in places:
        d = p["designator"]
        offs = offsets_for(lcsc_of[d], probed)
        for pn, o in offs.items():
            dd = pin_table.transform(o, p.get("rotation", 0))
            x, y = int(p["x"]) + dd[0], int(p["y"]) + dd[1]
            all_pins[(d, str(pn))] = (x, y, pin_table.side_of(dd))

    keys = list(pin_net.keys())
    missing = [k for k in keys if k not in all_pins]
    if missing:
        raise SystemExit(f"pin_net 里有不存在的引脚：{missing}（检查实测引脚号）")

    # 同侧脚最小间距：脚距 <=14 的密脚优先放小 offset（保证竖段不伸到邻脚水平线的高度）
    side_ys = {}
    for k in keys:
        x, y, s = all_pins[k]
        side_ys.setdefault((k[0], s), []).append(y)
    min_pitch = {}
    for kk, ys in side_ys.items():
        ys = sorted(ys)
        diffs = [ys[i + 1] - ys[i] for i in range(len(ys) - 1) if ys[i + 1] > ys[i]]
        min_pitch[kk] = min(diffs) if diffs else 999

    small_offs = [6, -6, 5, -5, 8, -8, 7, -7, 12, -12, 10, -10]
    big_offs = [16, -16, 20, -20, 24, -24, 40, -40, 30, -30, 50, -50, -6, -12]
    cands_for = {}
    for k in keys:
        pitch = min_pitch[(k[0], all_pins[k][2])]
        cands_for[k] = (small_offs + big_offs) if pitch <= 14 else (big_offs + small_offs)

    # 约束最紧（同侧脚数多、脚距小）的先选
    side_cnt = {}
    for k in keys:
        side_cnt[all_pins[k][2]] = side_cnt.get(all_pins[k][2], 0) + 1
    order = sorted(keys, key=lambda k: (min_pitch[(k[0], all_pins[k][2])] > 14, -side_cnt[all_pins[k][2]], -all_pins[k][1], k[0]))

    chosen: dict = {}

    def candidate_ok(k, off):
        x, y, side = all_pins[k]
        net = pin_net[k]
        segs, port = lead_geom(x, y, side, off)
        for (sx, sy), (ex, ey) in segs:
            if not (40 <= sx <= 1130 and 30 <= sy <= 805 and 40 <= ex <= 1130 and 30 <= ey <= 805):
                return None
        for k2, (ox, oy, _) in all_pins.items():
            if k2 == k:
                continue
            for a1, a2 in segs:
                if pt_on_seg((ox, oy), a1, a2, margin=3):
                    return None
        for k2, (_, segs2, port2) in chosen.items():
            if pin_net[k2] != net:
                for s1 in segs:
                    for s2 in segs2:
                        if seg_touch(s1[0], s1[1], s2[0], s2[1]):
                            return None
                if port == port2 or (abs(port[0] - port2[0]) < 8 and abs(port[1] - port2[1]) < 8):
                    return None
                for a1, a2 in segs2:
                    if pt_on_seg(port, a1, a2, margin=2):
                        return None
            else:
                # 同网也不允许端口点互相重合，避免叠在一起
                if port == port2:
                    return None
        for k2, (ox, oy, _) in all_pins.items():
            if k2 != k and abs(port[0] - ox) < 6 and abs(port[1] - oy) < 6:
                return None
        return (off, segs, port)

    budget = [200000]

    def dfs(i):
        if i == len(order):
            return True
        budget[0] -= 1
        if budget[0] <= 0:
            raise RuntimeError("DFS budget exhausted")
        k = order[i]
        for off in cands_for[k]:
            got = candidate_ok(k, off)
            if got is not None:
                chosen[k] = got
                if dfs(i + 1):
                    return True
                del chosen[k]
        return False

    if not dfs(0):
        raise SystemExit("引脚布局回溯搜索在预算内未找到无碰撞方案，请拉大器件间距或减小块内端口密度")

    steps = []
    for k in sorted(keys, key=lambda k: (k[0], k[1])):
        off = chosen[k][0]
        net = pin_net[k]
        style = "gnd" if net.upper() in ("GND", "AGND", "PGND") or "GND" in net.upper() else "power"
        steps.append({"action": "attach_port", "arguments": {
            "designator": k[0], "pin": k[1], "net_name": net, "style": style, "offset": off,
        }})
    return steps


def cap_gnd_top(lcsc: str, probed: dict) -> tuple[str, str]:
    """竖放电容返回 (下脚号→GND, 上脚号→电源)；横放返回 (pin1, pin2)。"""
    offs = offsets_for(lcsc, probed)
    ks = sorted(offs, key=lambda k: offs[k][1])
    if offs[ks[0]][1] != offs[ks[1]][1]:
        return ks[0], ks[1]  # y 最小的在下方接 GND
    return "1", "2"


def led_pins(probed: dict) -> tuple[str, str]:
    card = component_kb.load_card("C2286")
    a = next(k for k, v in card["pins"].items() if "ANODE" in v["name"])
    k = next(k for k, v in card["pins"].items() if "CATHODE" in v["name"])
    return a, k


def diode_ka(probed: dict) -> tuple[str, str]:
    card = component_kb.load_card("C129869")
    k = next(pn for pn, v in card["pins"].items() if v.get("role") == "cathode")
    a = next(pn for pn, v in card["pins"].items() if v.get("role") == "anode")
    return k, a


def grid_pos(n: int, w: int = 240, h: int = 220, cx: int = 585, cy: int = 450, cols: int = 4):
    rows = (n + cols - 1) // cols
    out = []
    for i in range(n):
        r, c = divmod(i, cols)
        col_n = min(cols, n - r * cols)
        row_w = (col_n - 1) * w
        x = cx - row_w // 2 + c * w
        y = cy + (rows - 1) * h // 2 - r * h
        out.append((x, y))
    return out


def make_template(tid: str, name: str, summary: str, archetype: str, bom: list, nets: dict, probed: dict, spacing=(240, 220)):
    lcsc_of = {b["designator"]: b["lcsc"] for b in bom}
    positions = grid_pos(len(bom), w=spacing[0], h=spacing[1])
    place = [{"designator": b["designator"], "x": x, "y": y, "rotation": 0}
             for b, (x, y) in zip(bom, positions)]
    pin_net = {}
    for net, pins in nets.items():
        for dp in pins:
            d, pn = dp.split(".", 1)
            if (d, pn) in pin_net and pin_net[(d, pn)] != net:
                raise SystemExit(f"{tid}: {dp} 同时属于 {pin_net[(d,pn)]} 和 {net}")
            pin_net[(d, pn)] = net
    steps = plan_attach_ports(place, lcsc_of, pin_net, probed)
    expected_pins = sum(len(v) for v in nets.values())
    t = {
        "id": tid, "name": name, "level": "T2", "task_id": "",
        "archetype": archetype, "aliases": [], "summary": summary, "slots": {},
        "bom": bom, "nets": nets, "place": place, "steps": steps,
        "verified": {
            "date": "2026-12-31", "source_script": "scratch/build_new_templates.py",
            "datasheet_driven": True, "derived_pins": expected_pins, "authoritative_pins": expected_pins,
            "nets_gaps": [], "placeable": False,
            "note": "已生成，待 scratch/verify_template_plan.py 真实落图回读全对后再把 placeable 改 True",
        },
    }
    # 自检：位号集合一致、引脚都在实测偏移表内
    assert {b["designator"] for b in bom} == {p["designator"] for p in place}
    t_json = LIB / f"{tid}.json"
    t_json.write_text(json.dumps(t, ensure_ascii=False, indent=2), encoding="utf-8")
    sc_errs = binder.check_selfconsistency(tid)
    assert not sc_errs, f"{tid} selfconsistency: {sc_errs}"
    plan = binder.bind(tid, template=t)
    assert len(plan["places"]) == len(bom) and len(plan["steps"]) == len(steps)
    print(f"[OK] {tid}: {len(bom)} 器件 / {len(nets)} 网 / {expected_pins} 脚 / {len(steps)} 步（碰撞规划通过）")


def main():
    probed = json.loads(PROBED_P.read_text(encoding="utf-8")) if PROBED_P.exists() else {}
    ka_led = led_pins(probed)
    kd, ad = diode_ka(probed)
    r_c182, r_c102 = cap_gnd_top("C183163", probed)
    t_10g, t_10p = cap_gnd_top("C377778", probed)
    c22_g, c22_p = cap_gnd_top("C129303", probed)

    # 1) MT2492 DC-DC 降压 12V -> 3.3V（手册典型电路 + R1/R2 公式计算）
    make_template(
        "dcdc_buck_mt2492_3v3", "MT2492 同步降压 12V 转 3.3V",
        "12V 经 MT2492 同步降压到 3.3V：输入 22uF 陶瓷电容，BS-SW 自举 22nF，4.7uH 功率电感，R1=45.3k/R2=10k 设定 Vout=0.6*(1+45.3/10)=3.32V，EN 经 100k 上拉自启动。",
        "dcdc_buck",
        [
            {"designator": "U1", "lcsc": "C89358", "value": "MT2492", "kind": "DC-DC降压", "footprint": "SOT-23-6"},
            {"designator": "L1", "lcsc": "C285712", "value": "4.7uH", "kind": "功率电感", "footprint": "SMD-7.3x6.6"},
            {"designator": "C1", "lcsc": "C129303", "value": "22uF 25V", "kind": "电容", "footprint": "0805"},
            {"designator": "C2", "lcsc": "C129303", "value": "22uF 25V", "kind": "电容", "footprint": "0805"},
            {"designator": "C3", "lcsc": "C596326", "value": "22nF", "kind": "电容", "footprint": "0603"},
            {"designator": "R1", "lcsc": "C245971", "value": "45.3kΩ 1%", "kind": "电阻", "footprint": "0603"},
            {"designator": "R2", "lcsc": "C25804", "value": "10kΩ 1%", "kind": "电阻", "footprint": "0603"},
            {"designator": "REN", "lcsc": "C116674", "value": "100kΩ 1%", "kind": "电阻", "footprint": "0603"},
        ],
        {
            "VIN12V": ["U1.5", f"C1.{c22_p}", "REN.1"],
            "GND": ["U1.2", f"C1.{c22_g}", f"C2.{c22_g}", "R2.2"],
            "BS": ["U1.1", "C3.1"],
            "SW": ["U1.6", "L1.1", "C3.2"],
            "V3V3": ["L1.2", f"C2.{c22_p}", "R1.1"],
            "FB": ["U1.3", "R1.2", "R2.1"],
            "EN": ["U1.4", "REN.2"],
        },
        probed, spacing=(250, 230),
    )

    # 2) CH340C USB 转 TTL 串口（5V 供电，V3 接 0.1uF，XI 脚 7 悬空，R232 接地，D+ D- 不串电阻）
    make_template(
        "usb_uart_ch340c_5v", "CH340C USB 转 TTL 串口（5V 供电）",
        "CH340C 5V 供电 USB 转串口：VCC(16) 并 100nF 去耦和 10uF 储能，V3(4) 外接 100nF 到 GND（不接 VCC），UD+/UD- 直连 USB_DP/USB_DM 不串电阻，内置晶振 7 脚悬空，R232(15) 接地关闭 RS232 辅助，引出 TXD/RXD/CTS/DTR/RTS，5V 经 1k 限流点亮电源 LED。",
        "usb_uart_bridge",
        [
            {"designator": "U1", "lcsc": "C84681", "value": "CH340C", "kind": "USB转串口", "footprint": "SOP-16"},
            {"designator": "C1", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
            {"designator": "C2", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
            {"designator": "C3", "lcsc": "C377778", "value": "10uF", "kind": "电容", "footprint": "0805"},
            {"designator": "R1", "lcsc": "C269704", "value": "1kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "D1", "lcsc": "C2286", "value": "红色LED", "kind": "LED", "footprint": "0603"},
        ],
        {
            "USB_5V": ["U1.16", f"C1.{r_c102}", f"C3.{t_10p}", "R1.1"],
            "GND": ["U1.1", "U1.15", f"C1.{r_c182}", f"C2.{r_c182}", f"C3.{t_10g}", f"D1.{ka_led[1]}"],
            "V3": ["U1.4", f"C2.{r_c102}"],
            "LED_A": ["R1.2", f"D1.{ka_led[0]}"],
            "USB_DP": ["U1.5"],
            "USB_DM": ["U1.6"],
            "TXD": ["U1.2"],
            "RXD": ["U1.3"],
            "CTS_N": ["U1.9"],
            "DTR_N": ["U1.13"],
            "RTS_N": ["U1.14"],
        },
        probed, spacing=(260, 230),
    )

    # 3) AO3401A PMOS 高边防反接保护（按 ADI 应用笔记：体二极管 D→S，D 接输入、S 接负载）
    make_template(
        "pmos_reverse_protection", "AO3401A PMOS 电源防反接保护（5~9V 输入）",
        "高边 PMOS 防反接：输入 VIN_RAW 接 AO3401A 漏极 D(3)，源极 S(2) 输出 VIN_PROT 给负载（使体二极管方向 D→S 顺正常电流），栅极 G(1) 经 20k 下拉到 GND；输出端并 100nF 与 LED 电源指示。输入限 4.5~9V 以保证 Vgs 不超过 ±12V。",
        "reverse_polarity_pmos",
        [
            {"designator": "Q1", "lcsc": "C15127", "value": "AO3401A", "kind": "P沟道MOSFET", "footprint": "SOT-23"},
            {"designator": "R1", "lcsc": "C269707", "value": "20kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "C1", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
            {"designator": "R2", "lcsc": "C269704", "value": "1kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "D1", "lcsc": "C2286", "value": "红色LED", "kind": "LED", "footprint": "0603"},
        ],
        {
            "VIN_RAW": ["Q1.3"],
            "GATE": ["Q1.1", "R1.1"],
            "VIN_PROT": ["Q1.2", f"C1.{r_c102}", "R2.1"],
            "GND": [f"C1.{r_c182}", "R1.2", f"D1.{ka_led[1]}"],
            "LED_A": ["R2.2", f"D1.{ka_led[0]}"],
        },
        probed, spacing=(250, 220),
    )

    # 4) S8050 NPN 低边开关驱动（带基极下拉与 1N4148W 续流二极管；外部 5V 感性负载接 VCC5V-LOAD_SW）
    make_template(
        "npn_lowside_driver_5v", "S8050 NPN 低边负载驱动（带续流保护）",
        "5V 感性负载（继电器/蜂鸣器，≤100mA，外接于 VCC5V 与 LOAD_SW 端口间）低边开关：S8050 发射极 E(2) 接地、集电极 C(3) 接 LOAD_SW，MCU 控制信号 DRV_IN 经 1k 限流接基极 B(1)，基极 10k 下拉到 GND 防上电误触发，1N4148W 续流二极管阴极(K,1脚) 接 VCC5V、阳极(A,2脚) 接 LOAD_SW。",
        "bjt_lowside_driver",
        [
            {"designator": "Q1", "lcsc": "C2146", "value": "S8050", "kind": "NPN三极管", "footprint": "SOT-23"},
            {"designator": "D1", "lcsc": "C129869", "value": "1N4148W", "kind": "二极管", "footprint": "SOD-123"},
            {"designator": "R1", "lcsc": "C269704", "value": "1kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R2", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        ],
        {
            "VCC5V": [f"D1.{kd}"],
            "LOAD_SW": ["Q1.3", f"D1.{ad}"],
            "BASE": ["Q1.1", "R1.2", "R2.1"],
            "DRV_IN": ["R1.1"],
            "GND": ["Q1.2", "R2.2"],
        },
        probed, spacing=(260, 230),
    )

    # 5) LM393 电池低电压检测告警（开集上拉 + 迟滞可选 + 未用通道正确端接 + LED）
    make_template(
        "lm393_low_batt_alarm", "LM393 电池欠压比较告警（开集上拉）",
        "LM393 监测 VBAT_IN：20k/20k 分压得 VSENSE=VBAT/2 接 IN1+(3)，VCC5V 经两组 20k 分压得参考 VREF=2.5V 接 IN1-(2)；当 VBAT<5V 时 OUT1(1) 开集输出拉低，10k 上拉电阻保证高电平有效，低电平时经 1k 电阻点亮 LED。VCC 就近 100nF 去耦，未用通道 IN2+(5) 接 VREF、IN2-(6) 接 GND 使输出关断、OUT2(7) 悬空。",
        "comparator_alarm",
        [
            {"designator": "U1", "lcsc": "C504553", "value": "LM393", "kind": "双比较器", "footprint": "SOP-8"},
            {"designator": "C1", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
            {"designator": "R1", "lcsc": "C269707", "value": "20kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R2", "lcsc": "C269707", "value": "20kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R3", "lcsc": "C269707", "value": "20kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R4", "lcsc": "C269707", "value": "20kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R5", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R6", "lcsc": "C269704", "value": "1kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "D1", "lcsc": "C2286", "value": "红色LED", "kind": "LED", "footprint": "0603"},
        ],
        {
            "VCC5V": ["U1.8", f"C1.{r_c102}", "R1.1", "R5.1", "R6.1"],
            "GND": ["U1.4", "U1.6", f"C1.{r_c182}", "R2.2", "R4.2"],
            "VREF": ["U1.2", "U1.5", "R1.2", "R2.1"],
            "VBAT_IN": ["R3.1"],
            "VSENSE": ["U1.3", "R3.2", "R4.1"],
            "ALARM": ["U1.1", "R5.2", f"D1.{ka_led[1]}"],
            "LED_A": ["R6.2", f"D1.{ka_led[0]}"],
        },
        probed, spacing=(235, 215),
    )

    # 6) TL431 2.5V 精密基准源（K 与 REF 短接，1k 限流保证 Ika≈2.5mA≥1mA，输入侧 100nF 去耦）
    make_template(
        "tl431_vref_2v5", "TL431 2.495V 精密基准源",
        "按手册 2.5V 并联基准典型用法：5V 输入经 1k 限流电阻接阴极 K(1)，K 与 REF(2) 短接构成闭环参考，阳极 A(3) 接 GND，Ika≈(5-2.495)/1k≈2.5mA 满足 ≥1mA 最小稳压电流；20k 负载电阻模拟后端分压采样负载（VREF25≈2.495V，负载电流约 0.12mA 后 Ika 仍 >2mA）；100nF 去耦放在 5V 输入侧，阴极输出端不直接挂电容以避开容性负载不稳定区。",
        "voltage_reference",
        [
            {"designator": "U1", "lcsc": "C2887585", "value": "TL431", "kind": "可调基准", "footprint": "SOT-23-3"},
            {"designator": "R1", "lcsc": "C269704", "value": "1kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "R2", "lcsc": "C269707", "value": "20kΩ", "kind": "电阻", "footprint": "0603"},
            {"designator": "C1", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
        ],
        {
            "VIN5V": ["R1.1", f"C1.{r_c102}"],
            "GND": ["U1.3", "R2.2", f"C1.{r_c182}"],
            "VREF25": ["U1.1", "U1.2", "R1.2", "R2.1"],
        },
        probed, spacing=(260, 230),
    )


if __name__ == "__main__":
    main()
