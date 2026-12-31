"""离线写入 3 张新手册卡（LM358 / 2N7002 / Type-C 16P）并把实测脚位合并进探测文件与 pin_table。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
KB = ROOT / "data" / "comp_kb"

CARDS = [
    {
        "lcsc": "C329455", "name": "LM358", "category": "运放", "package": "SOP-8", "footprint": "SOP-8",
        "manufacturer": "国产/通用 LM358", "value": "LM358",
        "description": "双通道通用运算放大器 LM358，单电源 3V~30V（或双电源 ±1.5V~±15V）供电，输入共模范围包含 GND，推挽输出（区别于 LM393 开集输出）。",
        "pins": {
            "1": {"name": "OUT1", "role": "output", "note": "通道1输出（推挽，可拉源/吸电流，无开集上拉要求）"},
            "2": {"name": "IN1-", "role": "input", "note": "通道1反相输入"},
            "3": {"name": "IN1+", "role": "input", "note": "通道1同相输入"},
            "4": {"name": "GND", "role": "ground", "note": "单电源时接 GND"},
            "5": {"name": "2IN+", "role": "input", "note": "通道2同相输入（未用通道须端接，不可悬空）"},
            "6": {"name": "2IN-", "role": "input", "note": "通道2反相输入"},
            "7": {"name": "OUT2", "role": "output", "note": "通道2输出"},
            "8": {"name": "VCC", "role": "power_in", "note": "正电源（如 +5V），就近 100nF 去耦到 GND"},
        },
        "electrical": {"supply_min_v": 3, "supply_max_v": 30, "output_type": "push_pull"},
        "typical_application": "同相放大：VOUT = VIN*(1+Rf/Rg)，Rf 接 OUT 与 IN- 之间、Rg 接 IN- 与参考（GND）之间；VIN 经串联电阻接 IN+。单电源下输入与输出摆幅约 0~VCC-1.5V，设计直流工作点要留够裕量。",
        "external_components": [
            {"role": "电源退耦电容", "value": "100nF", "note": "VCC(8) 到 GND，靠近芯片放置"},
            {"role": "反馈电阻 Rf/Rg", "value": "如 Rf=10k Rg=10k（增益 2）", "note": "增益 G=1+Rf/Rg，电阻精度影响增益精度"},
        ],
        "design_rules": [
            "同相放大闭环：OUT(1) 经 Rf 接 IN-(2)，IN-(2) 再经 Rg 到 GND/参考电压，不能缺反馈或把反馈接到 VCC。",
            "运放输出是推挽式，OUT 上不需要像 LM393 那样加上拉电阻。",
            "VCC(8) 必须加 100nF 退耦电容到 GND，GND(4) 接 GND。",
            "未使用的第二通道按跟随器端接：OUT2(7) 接 IN2-(6)，IN2+(5) 接 GND（或中点参考），绝不能让输入悬空。",
            "单电源 5V 供电时输入共模不要超过 VCC-1.5V（约 3.5V），输入输出信号幅度需留裕量。",
        ],
        "common_mistakes": [
            "把 LM358 当 LM393 开集输出用，多余加输出上拉；或反过来把 LM393 直接当运放做线性放大（开集不可做线性反馈）",
            "未用通道 5/6/7 脚悬空，导致输出振荡耗电发热",
            "反馈电阻接到 VCC 而非形成负反馈环路，运放饱和到电源轨",
            "输入信号超过共模范围（如 5V 供电时输入 4.5V）导致输出削顶/反相异常",
        ],
        "sources": ["TI LM358 Datasheet (SLOS068)", "立创 LM358 C329455"], "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C332103", "name": "2N7002", "category": "NMOS", "package": "SOT-23", "footprint": "SOT-23",
        "manufacturer": "通用 2N7002", "value": "2N7002",
        "description": "N 沟道小信号 MOSFET 2N7002，SOT-23，耐压 60V，Vgs(th) 典型约 2.1V（最大 3V），适用于 3.3V 驱动小负载开关和 I2C 双向电平转换。",
        "pins": {
            "1": {"name": "G", "role": "gate", "note": "栅极（静电敏感，开关驱动建议串 100Ω~1k 电阻或按电路需求直连）"},
            "2": {"name": "S", "role": "source", "note": "源极"},
            "3": {"name": "D", "role": "drain", "note": "漏极"},
        },
        "electrical": {"vds_max_v": 60, "vgs_th_typ_v": 2.1, "id_max_ma": 115},
        "typical_application": "I2C 双向电平转换（NXP AN10441）：Q1 G 接低压电源 LV(3.3V)、S 接低压数据线 SDA_LV、D 接高压数据线 SDA_HV；SDA_LV 用 10k 上拉到 LV(3.3V)，SDA_HV 用 10k 上拉到 HV(5V)；SCL 用同样电路的 Q2。",
        "external_components": [
            {"role": "I2C 低压侧上拉电阻", "value": "10kΩ", "note": "分别接在 SDA_LV、SCL_LV 与 3.3V 之间"},
            {"role": "I2C 高压侧上拉电阻", "value": "10kΩ", "note": "分别接在 SDA_HV、SCL_HV 与 5V 之间"},
        ],
        "design_rules": [
            "2N7002 用于 I2C 电平转换时：栅极 G 接低压侧电源（如 3.3V），源极 S 朝低压总线，漏极 D 朝高压总线。",
            "高低压两侧总线必须各自加上拉电阻到各自电源轨（10k 常用，速率高可降到 4.7k/2.2k），否则开漏总线无法拉高。",
            "I2C 电平转换原理依赖体二极管与 Vgs 导通：双向电平转换的体二极管方向为 S→D（2N7002 体二极管阳极在 S）。",
            "作小信号低边开关时 Vgs(th) 上限 3V，3.3V GPIO 直驱导通电阻偏大，大电流负载优先选逻辑电平 MOSFET（如 AO3400A）。",
        ],
        "common_mistakes": [
            "I2C 电平转换把 G 接到 5V 高压侧，导致低压 3.3V 侧总线也被拉到 5V 烧坏 3.3V MCU",
            "高低压两侧漏掉上拉电阻，总线一直是低电平无法通信",
            "把源极 S 与漏极 D 对调导致体二极管常导通，电平无法隔离",
        ],
        "sources": ["NXP AN10441 Level shifting techniques", "立创 C332103 2N7002-SOT23"], "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C668624", "name": "TYPE-C 16P(073)", "category": "连接器", "package": "USB-C-16P", "footprint": "USB-C-SMD",
        "manufacturer": "SHOU HAN", "value": "Type-C 16P",
        "description": "Type-C 16P 贴片母座（支持 USB 2.0 + CC + VBUS + SBU），纯受电 5V 取电只需处理 VBUS、GND、CC1、CC2 并做 USB2.0 数据线 A/B 并联。",
        "pins": {
            "A4B9": {"name": "VBUS", "role": "power_in", "note": "A4/B9 合并焊盘，接 5V VBUS 主电源"},
            "B4A9": {"name": "VBUS", "role": "power_in", "note": "B4/A9 合并焊盘，同样接 5V VBUS 主电源"},
            "A1B12": {"name": "GND", "role": "ground", "note": "GND 合并焊盘，接 GND"},
            "B1A12": {"name": "GND", "role": "ground", "note": "GND 合并焊盘，接 GND"},
            "1": {"name": "SHELL", "role": "ground", "note": "金属外壳固定脚，接 GND"},
            "2": {"name": "SHELL", "role": "ground", "note": "金属外壳固定脚，接 GND"},
            "3": {"name": "SHELL", "role": "ground", "note": "金属外壳固定脚，接 GND"},
            "4": {"name": "SHELL", "role": "ground", "note": "金属外壳固定脚，接 GND"},
            "A5": {"name": "CC1", "role": "cc", "note": "配置通道 CC1，纯受电设备(Sink)须独立接 5.1kΩ 下拉到 GND"},
            "B5": {"name": "CC2", "role": "cc", "note": "配置通道 CC2，纯受电设备(Sink)须独立接 5.1kΩ 下拉到 GND（不可与 CC1 共用一颗）"},
            "A6": {"name": "DP1", "role": "usb_dp", "note": "USB2.0 D+ A 面，与 B6(DP2) 短接为 USB_DP"},
            "B6": {"name": "DP2", "role": "usb_dp", "note": "USB2.0 D+ B 面，与 A6(DP1) 短接为 USB_DP"},
            "A7": {"name": "DN1", "role": "usb_dm", "note": "USB2.0 D- A 面，与 B7(DN2) 短接为 USB_DM"},
            "B7": {"name": "DN2", "role": "usb_dm", "note": "USB2.0 D- B 面，与 A7(DN1) 短接为 USB_DM"},
            "A8": {"name": "SBU1", "role": "nc_sbu", "note": "SBU1 辅助信号，USB2.0 纯取电应用悬空 NC"},
            "B8": {"name": "SBU2", "role": "nc_sbu", "note": "SBU2 辅助信号，USB2.0 纯取电应用悬空 NC"},
        },
        "electrical": {"default_sink_v": 5},
        "typical_application": "纯 5V 受电（USB-C Sink）：两个 VBUS 合并脚都接 VBUS_5V，两个 GND 脚与外壳脚接 GND；A5(CC1) 经一颗独立 5.1kΩ 电阻接 GND，B5(CC2) 经另一颗独立 5.1kΩ 电阻接 GND；A6/B6 并联接 USB_DP，A7/B7 并联接 USB_DM；SBU(A8/B8) 悬空；VBUS 加 10~22uF 储能/滤波电容到 GND。",
        "external_components": [
            {"role": "CC1 下拉电阻", "value": "5.1kΩ", "note": "A5(CC1) 到 GND，必须单独一颗"},
            {"role": "CC2 下拉电阻", "value": "5.1kΩ", "note": "B5(CC2) 到 GND，必须与 CC1 分开两颗"},
            {"role": "VBUS 滤波/储能电容", "value": "10uF~22uF", "note": "VBUS 到 GND（输入热插拔注意浪涌，大容量可选 22uF 陶瓷）"},
        ],
        "design_rules": [
            "CC1(A5) 和 CC2(B5) 必须各自用独立的 5.1kΩ 电阻下拉到 GND，绝对禁止两颗 CC 脚短接后共用一个电阻（会导致 C-to-C 线材无法识别取电）。",
            "纯 USB2.0 应用时 A6(DP1) 与 B6(DP2) 接同一 D+ 网络，A7(DN1) 与 B7(DN2) 接同一 D- 网络（正反插自动切换），不可 D+ 接 D-。",
            "两个 VBUS 合并脚（A4B9 与 B4A9）都要接入 5V 电源网络，两个 GND 合并脚和 1~4 外壳脚都接 GND。",
            "USB2.0 取电不用 SBU，A8/B8 保持悬空不接线；VBUS 就近加 10uF~22uF 电容到 GND。",
        ],
        "common_mistakes": [
            "CC1 与 CC2 短接共用一颗 5.1k 下拉，正反插或 C-to-C 纯 Type-C 充电线下无法识别 Sink 而不输出 5V",
            "漏接一侧的 VBUS 或 GND 合并脚（A4B9/B4A9 只接一个），单边供电触点电流翻倍且可靠性差",
            "误以为 CC 要直接接 MCU GPIO 上拉（Sink 是下拉 5.1k，只有 Source 才是上拉）",
        ],
        "sources": ["USB Type-C Specification (R2.0) Sink 端 Rd=5.1kΩ", "SHOU HAN TYPE-C 16P(073) C668624"], "confidence": "high", "updated": "2026-12-31",
    },
]


def main():
    for c in CARDS:
        (KB / f"{c['lcsc']}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
    # 更新 index.jsonl 并去重排序
    idx_p = KB / "index.jsonl"
    lines = []
    seen = set()
    for raw in idx_p.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        d = json.loads(raw)
        lc = d.get("lcsc")
        if lc not in seen:
            seen.add(lc)
            lines.append(d)
    for c in CARDS:
        if c["lcsc"] not in seen:
            lines.append({"lcsc": c["lcsc"], "name": c["name"], "category": c["category"]})
            seen.add(c["lcsc"])
    lines.sort(key=lambda x: x.get("lcsc", ""))
    idx_p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in lines), encoding="utf-8")

    # 合并脚位到 probed_pin_offsets.json
    offs_add = {
        "C329455": ("LM358", 8, {
            "1": [-45, 15], "2": [-45, 5], "3": [-45, -5], "4": [-45, -15],
            "5": [45, -15], "6": [45, -5], "7": [45, 5], "8": [45, 15],
        }, {"1": "1OUT", "2": "1IN-", "3": "1IN+", "4": "GND", "5": "2IN+", "6": "2IN-", "7": "2OUT", "8": "VCC"}),
        "C332103": ("2N7002", 3, {"1": [-20, 0], "2": [0, -20], "3": [0, 20]}, {"1": "G", "2": "S", "3": "D"}),
        "C668624": ("TYPE-C 16P(073)", 16, {
            "A1B12": [-30, -30], "B4A9": [-30, -20], "B8": [-30, -10], "B7": [-30, 0],
            "B6": [-30, 10], "B5": [-30, 20], "A8": [-30, 30], "A7": [-30, 40],
            "A6": [-30, 50], "A5": [-30, 60], "A4B9": [-30, 70], "B1A12": [-30, -30],
            "A1B12_x": None,
            "4": [-30, -70], "3": [-30, -60], "2": [-30, -50], "1": [-30, -40],
        }, {}),
    }
    # 修正 C668624 引脚坐标（与实测逐项一致，不重复 GND 脚名）
    tc_offsets = {
        "4": [-30, -70], "3": [-30, -60], "2": [-30, -50], "1": [-30, -40],
        "B1A12": [-30, -30], "B4A9": [-30, -20], "B8": [-30, -10], "B7": [0 - 30, 0],
        "B6": [-30, 10], "B5": [-30, 20], "A8": [-30, 30], "A7": [-30, 40],
        "A6": [-30, 50], "A5": [-30, 60], "A4B9": [-30, 70], "A1B12": [-30, 80],
    }
    offs_add["C668624"] = ("TYPE-C 16P(073)", 16, tc_offsets, {})

    pr_p = ROOT / "data" / "probed_pin_offsets.json"
    pr = json.loads(pr_p.read_text(encoding="utf-8"))
    for lc, (nm, n, offs, names) in offs_add.items():
        pr[lc] = {"name": nm, "err": None, "expected_count": n, "count_ok": len(offs) == n and len(set(map(tuple, offs.values()))) == n,
                  "pin_names": names, "offsets": offs}
    pr_p.write_text(json.dumps(pr, ensure_ascii=False, indent=2), encoding="utf-8")

    r = subprocess.run([sys.executable, "scratch/register_probed_pins.py"], cwd=str(ROOT), capture_output=True, text=True)
    print(r.stdout)
    print(r.stderr[-500:] if r.returncode else "OK")


if __name__ == "__main__":
    main()
