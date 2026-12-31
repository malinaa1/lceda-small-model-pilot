"""离线生成另外 3 块广覆盖手册模板（LM358 同相放大、2N7002 I2C 电平转换、Type-C 16P 受电）。"""
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import json  # noqa: E402
from build_new_templates import make_template  # noqa: E402
from actions import component_kb, pin_table  # noqa: E402

PROBED_P = ROOT / "data" / "probed_pin_offsets.json"
probed = json.loads(PROBED_P.read_text(encoding="utf-8"))

# 放宽 small_offs 使 14 连脚 pitch=10 的 Type-C 也能轻松排开
import build_new_templates as bnt  # noqa: E402


def offsets_extra(lcsc, probed):
    return {str(k): tuple(v) for k, v in probed[lcsc]["offsets"].items()}


# 对 small_offs 补充 6/-6/5/-5，提升 pitch10 密排成功率（通过 monkeypatch 常量或直接改模块源码常量）
src_p = ROOT / "scratch" / "build_new_templates.py"
src = src_p.read_text(encoding="utf-8")
if "small_offs = [6, -6, 5, -5, 8, -8, 7, -7" not in src:
    src = src.replace("small_offs = [8, -8, 6, -6, 12, -12, 10, -10]",
                      "small_offs = [6, -6, 5, -5, 8, -8, 7, -7, 12, -12, 10, -10]")
    src = src.replace("budget = [60000]", "budget = [200000]")
    src_p.write_text(src, encoding="utf-8")
    import importlib
    importlib.reload(bnt)

from build_new_templates import make_template as make_t  # noqa: E402

r_c183_g, r_c183_p = ("1", "2")
offs183 = probed["C183163"]["offsets"] if "C183163" in probed else pin_table.PART_PINS["C183163"]
ks = sorted(offs183, key=lambda k: offs183[k][1])
r_c183_g, r_c183_p = ks[0], ks[1]  # 下脚 GND，上脚电源

# 1) LM358 同相放大 G=2 + 未用通道跟随器端接到 GND
make_t(
    "opamp_lm358_noninv_gain2", "LM358 同相放大 2 倍（含未用通道端接）",
    "单电源 +5V 供电 LM358 同相放大：SIG_IN 经 1k 串联电阻接 IN1+(3)，Rf=10k 从 OUT1(1) 接 IN1-(2)，Rg=10k 从 IN1- 接 GND，闭环增益 G=1+Rf/Rg=2；VCC(8) 加 100nF 去耦，推挽输出 AMP_OUT 直接驱动后端；未用通道按跟随器端接 OUT2(7) 与 IN2-(6) 同网、IN2+(5) 接 GND。",
    "opamp_noninverting",
    [
        {"designator": "U1", "lcsc": "C329455", "value": "LM358", "kind": "双运放", "footprint": "SOP-8"},
        {"designator": "C1", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
        {"designator": "R1", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        {"designator": "R2", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        {"designator": "R3", "lcsc": "C269704", "value": "1kΩ", "kind": "电阻", "footprint": "0603"},
    ],
    {
        "VCC5V": ["U1.8", f"C1.{r_c183_p}"],
        "GND": ["U1.4", "U1.5", f"C1.{r_c183_g}", "R2.2"],
        "AMP_OUT": ["U1.1", "R1.1"],
        "FB_AMP": ["U1.2", "R1.2", "R2.1"],
        "INP": ["U1.3", "R3.2"],
        "SIG_IN": ["R3.1"],
        "CH2_FB": ["U1.7", "U1.6"],
    },
    probed, spacing=(250, 230),
)

# 2) 2N7002 I2C 双向电平转换（3.3V <-> 5V，SDA+SCL 两路）
make_t(
    "i2c_level_shifter_2n7002", "2N7002 I²C 双向电平转换（3.3V 转 5V）",
    "按 NXP AN10441 双向电平转换拓扑：Q1(SDA)/Q2(SCL) 栅极 G 接低压电源 V3V3_LV(3.3V)（绝不能接 5V），源极 S 接低压侧总线 SDA_33/SCL_33，漏极 D 接高压侧总线 SDA_5V/SCL_5V；四颗 10k 上拉电阻分别把 SDA_33/SCL_33 拉到 3.3V、把 SDA_5V/SCL_5V 拉到 5V；两侧电源各加 100nF 去耦。",
    "i2c_level_shifter",
    [
        {"designator": "Q1", "lcsc": "C332103", "value": "2N7002", "kind": "N沟道MOSFET", "footprint": "SOT-23"},
        {"designator": "Q2", "lcsc": "C332103", "value": "2N7002", "kind": "N沟道MOSFET", "footprint": "SOT-23"},
        {"designator": "R1", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        {"designator": "R2", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        {"designator": "R3", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        {"designator": "R4", "lcsc": "C25804", "value": "10kΩ", "kind": "电阻", "footprint": "0603"},
        {"designator": "C1", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
        {"designator": "C2", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
    ],
    {
        "V3V3_LV": ["Q1.1", "Q2.1", "R1.1", "R3.1", f"C1.{r_c183_p}"],
        "V5V_HV": ["R2.1", "R4.1", f"C2.{r_c183_p}"],
        "GND": [f"C1.{r_c183_g}", f"C2.{r_c183_g}"],
        "SDA_33": ["Q1.2", "R1.2"],
        "SDA_5V": ["Q1.3", "R2.2"],
        "SCL_33": ["Q2.2", "R3.2"],
        "SCL_5V": ["Q2.3", "R4.2"],
    },
    probed, spacing=(255, 230),
)

# 3) Type-C 16P 纯受电取电（CC1/CC2 独立 5.1k，D+ A6/B6 并接，SBU 悬空）
make_t(
    "typec_16p_cc_5v_sink", "Type-C 16P USB2.0 受电取电（独立 CC 下拉）",
    "USB-C 16P 母座做 5V Sink：两个 VBUS 合并脚 A4B9/B4A9 同接 VBUS_5V，GND 合并脚 A1B12/B1A12 及外壳脚 1~4 接 GND；CC1(A5) 和 CC2(B5) 各自用独立的 5.1kΩ 电阻 R1/R2 下拉到 GND（绝不共用一颗）；USB2.0 数据线 A6(DP1) 与 B6(DP2) 并接为 USB_DP、A7(DN1) 与 B7(DN2) 并接为 USB_DM；SBU(A8/B8) 悬空不接；VBUS 并 10uF 储能和 100nF 高频去耦电容。",
    "usb_c_sink_power",
    [
        {"designator": "J1", "lcsc": "C668624", "value": "TYPE-C 16P(073)", "kind": "Type-C母座", "footprint": "USB-C-16P"},
        {"designator": "R1", "lcsc": "C23186", "value": "5.1kΩ 1%", "kind": "电阻", "footprint": "0603"},
        {"designator": "R2", "lcsc": "C23186", "value": "5.1kΩ 1%", "kind": "电阻", "footprint": "0603"},
        {"designator": "C1", "lcsc": "C377778", "value": "10uF", "kind": "电容", "footprint": "0805"},
        {"designator": "C2", "lcsc": "C183163", "value": "100nF", "kind": "电容", "footprint": "0603"},
    ],
    {
        "VBUS_5V": ["J1.A4B9", "J1.B4A9", "C1.2", "C2.2"],
        "GND": ["J1.A1B12", "J1.B1A12", "J1.1", "J1.2", "J1.3", "J1.4",
                "R1.2", "R2.2", "C1.1", "C2.1"],
        "CC1": ["J1.A5", "R1.1"],
        "CC2": ["J1.B5", "R2.1"],
        "USB_DP": ["J1.A6", "J1.B6"],
        "USB_DM": ["J1.A7", "J1.B7"],
    },
    probed, spacing=(260, 240),
)
