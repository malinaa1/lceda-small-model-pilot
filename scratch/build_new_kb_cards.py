"""离线新建/更新器件手册知识库卡片（依据官方数据手册与立创商品参数，不联网、不动 EDA）。"""
import json
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
KB = ROOT / "data" / "comp_kb"

NEW = [
    {
        "lcsc": "C84681", "name": "CH340C", "category": "USB转串口", "package": "SOP-16", "footprint": "SOP-16",
        "manufacturer": "WCH(沁恒)", "value": "CH340C",
        "description": "内置晶振 USB 转 TTL 串口芯片，SOP-16；支持 5V 或 3.3V 供电。",
        "template_values": ["CH340C"], "template_kinds": ["USB转串口"], "used_in_templates": [],
        "pins": {
            "1": {"name": "GND", "role": "ground"},
            "2": {"name": "TXD", "role": "uart_tx", "note": "串行数据输出，接 MCU 的 RXD"},
            "3": {"name": "RXD", "role": "uart_rx", "note": "串行数据输入（内置可控上下拉），接 MCU 的 TXD"},
            "4": {"name": "V3", "role": "v3_reg", "note": "5V 供电时外接 0.1uF 电容到 GND；3.3V 供电时接 VCC"},
            "5": {"name": "UD+", "role": "usb_dp", "note": "直接连 USB D+，不要串联电阻"},
            "6": {"name": "UD-", "role": "usb_dm", "note": "直接连 USB D-，不要串联电阻"},
            "7": {"name": "XI/NC", "role": "nc", "note": "CH340C 内部集成晶振，此脚为空脚必须悬空"},
            "8": {"name": "OUT#", "role": "output", "note": "MODEM 通用输出，不用可悬空"},
            "9": {"name": "CTS#", "role": "input", "note": "清除发送，内置上拉，低有效"},
            "10": {"name": "DSR#", "role": "input", "note": "数据装置就绪，内置上拉，可悬空"},
            "11": {"name": "RI#", "role": "input", "note": "振铃指示，内置上拉，可悬空"},
            "12": {"name": "DCD#", "role": "input", "note": "载波检测，内置上拉，可悬空"},
            "13": {"name": "DTR#", "role": "output", "note": "数据终端就绪，可用于 MCU 自动下载"},
            "14": {"name": "RTS#", "role": "output", "note": "请求发送，可用于 MCU 复位控制"},
            "15": {"name": "R232", "role": "input", "note": "RS232 辅助使能，内置下拉；普通 TTL 串口接地"},
            "16": {"name": "VCC", "role": "power_in", "note": "正电源输入，就近外接 0.1uF 退耦电容"},
        },
        "electrical": {"vcc_5v": "4.5~5.5V，V3 接 0.1uF 到 GND", "vcc_3v3": "3.0~3.6V，V3 接 VCC"},
        "typical_application": [
            "5V 供电：VCC(16) 接 5V 并加 0.1uF 退耦，V3(4) 接 0.1uF 电容到 GND。",
            "UD+(5)、UD-(6) 直接连 USB D+/D-，禁止串电阻。",
            "CH340C 的 XI(7) 必须悬空（内部集成晶振，不能接晶振也不能接地）。",
            "普通 TTL 串口：R232(15) 接 GND，TXD(2) 对 MCU RXD，RXD(3) 对 MCU TXD。",
        ],
        "external_components": [
            {"role": "VCC 退耦电容", "value": "100nF", "note": "靠近 16 脚，到 GND"},
            {"role": "V3 退耦电容(5V供电)", "value": "100nF", "note": "V3 脚到 GND，不能悬空也不能直接接 5V"},
            {"role": "USB 电源储能电容", "value": "1uF~10uF", "note": "VBUS 到 GND"},
        ],
        "design_rules": [
            "5V 供电时 V3 脚必须接 100nF 到 GND；只有 3.3V 供电时才把 V3 接 VCC。",
            "UD+/UD- 直连 USB 数据线，不加串联电阻。",
            "CH340C 不需要外部晶振，7 脚 XI 必须悬空。",
            "普通串口应用 R232(15) 接 GND（低电平关闭 RS232 辅助）。",
        ],
        "common_mistakes": [
            "把 V3 脚悬空或接到 5V，导致 5V 模式下 USB 工作异常",
            "给 CH340C 的 7 脚接了晶振或拉地，造成 NC 脚误连接",
        ],
        "sources": [
            {"title": "WCH CH340 数据手册（C84681 官方 PDF）", "url": "https://atta.szlcsc.com/upload/public/pdf/source/20200819/C84681_ADBED554CE321879DBD6B1D06488689C.pdf"},
            {"title": "CH340DS1 English datasheet", "url": "https://cdn.sparkfun.com/assets/5/0/a/8/5/CH340DS1.PDF"},
            {"title": "LCSC C84681 商品页", "url": "https://item.szlcsc.com/"},
        ],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C89358", "name": "MT2492", "category": "DC-DC降压", "package": "SOT-23-6", "footprint": "SOT-23-6",
        "manufacturer": "西安航天民芯 Aerosemi", "value": "MT2492",
        "description": "2A、4.5V~16V 输入、600kHz 同步降压转换器，内置补偿，无需肖特基续流二极管。",
        "template_values": ["MT2492"], "template_kinds": ["DC-DC降压"], "used_in_templates": [],
        "pins": {
            "1": {"name": "BS", "role": "bootstrap", "note": "自举电容接在 BS(1) 与 SW(6) 之间（典型 22nF）"},
            "2": {"name": "GND", "role": "ground"},
            "3": {"name": "FB", "role": "feedback", "note": "接 R1/R2 分压中点，VFB=0.6V"},
            "4": {"name": "EN", "role": "enable", "note": "高电平使能（可用 100k 电阻上拉到 VIN），低电平关断"},
            "5": {"name": "VIN", "role": "power_in", "note": "4.5~16V 电源输入，就近放 22uF 陶瓷输入电容"},
            "6": {"name": "SW", "role": "switch_node", "note": "开关节点，接功率电感 L1 与自举电容"},
        },
        "electrical": {"vin": "4.5~16V", "vfb": "0.6V", "iout_max": "2A", "fsw": "600kHz", "inductor": "4.7~22uH"},
        "typical_application": [
            "典型降压：VIN 并 22uF 到 GND；BS 与 SW 之间接 22nF 自举电容；SW 经 L1(4.7~22uH) 到 VOUT。",
            "反馈：R1 接 VOUT 到 FB，R2 接 FB 到 GND，R2 = R1 / (Vout/0.6 - 1)。",
            "EN 可通过电阻上拉到 VIN 实现上电自启动。",
            "输出电容用低 ESR 陶瓷电容（如 22uF），靠近输出端。",
        ],
        "external_components": [
            {"role": "输入电容", "value": "22uF 陶瓷", "note": "VIN 到 GND"},
            {"role": "自举电容", "value": "22nF", "note": "必须跨接在 BS 与 SW 之间，不是接地"},
            {"role": "功率电感", "value": "4.7~22uH（Isat≥1.25×Iout）", "note": "SW 到 VOUT，不能用普通信号电感"},
            {"role": "反馈电阻 R1/R2", "value": "Vout=0.6*(1+R1/R2)", "note": "例如 R1=45.3k R2=10k 得 3.32V"},
        ],
        "design_rules": [
            "Vout = 0.6*(1 + R1/R2)，R1 从 VOUT 接 FB、R2 从 FB 接 GND，方向不可颠倒。",
            "自举电容 22nF 必须接在 BS(1) 与 SW(6) 两端。",
            "同步整流内置下管，不需要外部肖特基续流二极管。",
            "EN 不可悬空，需上拉到 VIN 或外接使能控制。",
        ],
        "common_mistakes": [
            "把自举电容从 BS 接地（应该接 SW）",
            "反馈分压 R1/R2 上下颠倒导致输出电压不对",
        ],
        "sources": [
            {"title": "MT2492 Datasheet (C89358, Aerosemi)", "url": "https://wmsc.lcsc.com/wmsc/upload/file/pdf/v2/lcsc/2212101330_XI-AN-Aerosemi-Tech-MT2492_C89358.pdf"},
            {"title": "立创商城 MT2492 商品页", "url": "https://item.szlcsc.com/90538.html"},
        ],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C15127", "name": "AO3401A", "category": "P沟道MOSFET", "package": "SOT-23", "footprint": "SOT-23",
        "manufacturer": "AOS", "value": "AO3401A",
        "description": "30V P沟道增强型 MOSFET，低 RDS(on)，常用于高边负载开关与电源防反接保护。",
        "template_values": ["AO3401A"], "template_kinds": ["MOSFET", "防反接"], "used_in_templates": [],
        "pins": {
            "1": {"name": "G", "role": "gate", "note": "栅极，P沟道低电平导通（相对 Source 负压）"},
            "2": {"name": "S", "role": "source", "note": "源极"},
            "3": {"name": "D", "role": "drain", "note": "漏极"},
        },
        "electrical": {"vds": "-30V", "vgs_max": "±12V", "vgs_th": "约 -0.9V", "id": "-4A", "rdson": "60mΩ @ Vgs=-4.5V"},
        "typical_application": [
            "防反接高边开关（ADI/Nexperia 应用笔记）：PMOS 体二极管电流方向为 D→S，正常电流方向应从 D 流向 S，即 D(3) 接输入电源、S(2) 接负载，栅极(1) 经 10k~47k 电阻下拉到 GND。",
            "正接时体二极管先导通抬升 S 电位使 Vgs 为负，MOSFET 完全导通；电源反接时体二极管反偏且 Vgs≈0，PMOS 关断。",
            "Vgs 绝对最大额定值仅 ±12V，输入电压不宜超过 9~10V，高压输入需加 GS 稳压管/分压保护。",
        ],
        "external_components": [
            {"role": "栅极下拉电阻", "value": "10k~47k", "note": "G 到 GND，确保正接时建立 Vgs 负压"},
        ],
        "design_rules": [
            "AO3401A 引脚 1=G、2=S、3=D；PMOS 防反接高边用法 D 接输入、S 接负载。",
            "Vgs 耐压只有 ±12V，不能超压驱动栅源极。",
        ],
        "common_mistakes": [
            "按 NMOS 习惯把 S 接电源导致体二极管一直正偏失去防反接",
            "12V 以上输入直接栅极接地，Vgs 超出 ±12V 损坏栅氧",
        ],
        "sources": [
            {"title": "AOS AO3401A 官方产品页", "url": "https://www.aosmd.com/zh/products/mosfets/p-channel-mosfets-8v-60v/ao3401a"},
            {"title": "ADI Reverse-Current Circuitry Protection", "url": "https://www.analog.com/cn/resources/design-notes/reversecurrent-circuitry-protection.html"},
            {"title": "立创商城 AO3401A 商品页", "url": "https://item.szlcsc.com/15801.html"},
        ],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C2146", "name": "S8050 J3Y", "category": "NPN三极管", "package": "SOT-23", "footprint": "SOT-23",
        "manufacturer": "CJ(江苏长电/长晶)", "value": "S8050",
        "description": "NPN 开关三极管，Ic 0.5A，Vceo 25V，hFE 200~350（J3Y 丝印），SOT-23。",
        "template_values": ["S8050"], "template_kinds": ["三极管", "低边驱动"], "used_in_templates": [],
        "pins": {
            "1": {"name": "B", "role": "base", "note": "基极（部分厂牌 SOT-23 排列不同，务必按 C2146 手册 1=B/2=E/3=C）"},
            "2": {"name": "E", "role": "emitter", "note": "发射极"},
            "3": {"name": "C", "role": "collector", "note": "集电极"},
        },
        "electrical": {"ic_max": "0.5A", "vceo": "25V", "hfe": "200~350", "vbe_sat": "约0.7V"},
        "typical_application": [
            "低边开关：E(2) 接 GND，负载接在 VCC 与 C(3) 之间；控制信号经基极电阻 Rb 接到 B(1)。",
            "基极电流估算 Ib≈(Vdrv-0.7)/Rb，按强制 β≈10~30 设计饱和驱动（例如 3.3V 经 1k 驱动约 100mA 负载）。",
            "B-E 之间并 10k 下拉电阻，保证 MCU 上电复位期间可靠关断。",
            "继电器/蜂鸣器等感性负载必须在线圈两端反并联续流二极管（阴极接 VCC、阳极接 C 极节点）。",
        ],
        "external_components": [
            {"role": "基极限流电阻", "value": "1kΩ", "note": "MCU GPIO 到 B 极，限基极电流"},
            {"role": "基极下拉电阻", "value": "10kΩ", "note": "B 到 GND，防上电误导通"},
            {"role": "续流二极管(感性负载)", "value": "1N4148W", "note": "阴极接 VCC、阳极接 C 极"},
        ],
        "design_rules": [
            "C2146 SOT-23 引脚定义为 1=B、2=E、3=C，不要套别的封装排列。",
            "感性负载必须加续流二极管且极性为反并联（阴极朝 VCC）。",
        ],
        "common_mistakes": [
            "续流二极管接成正向串联导致电源被短路",
            "基极不加限流电阻直接接 GPIO 烧坏引脚",
        ],
        "sources": [
            {"title": "CJ 长晶 AD-S8050 数据手册", "url": "https://www.jscj-elec.com/uploads/pdf/20221009/AD-S8050%20series.pdf"},
            {"title": "立创商城 C2146 商品参数", "url": "https://item.szlcsc.com/2503.html"},
        ],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C285712", "name": "4.7uH 功率电感", "category": "功率电感", "package": "SMD 7.3x6.6mm", "footprint": "SMD-7.3x6.6",
        "manufacturer": "Chilisin(奇力新)", "value": "4.7uH",
        "description": "一体成型屏蔽功率电感 4.7uH ±20%，Isat 6.5A，DCR 33mΩ。",
        "template_values": ["4.7uH"], "template_kinds": ["电感"], "used_in_templates": [],
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "electrical": {"l": "4.7uH", "isat": "6.5A", "irms": "5.5A", "dcr": "33mΩ"},
        "typical_application": ["DC-DC 降压输出滤波/储能电感，例如 MT2492 的 SW 到 VOUT 之间（手册推荐 4.7~22uH）。"],
        "external_components": [],
        "design_rules": ["降压 DC-DC 电感必须选饱和电流大于最大输出电流 25% 以上的功率电感。"],
        "common_mistakes": ["拿高 DCR 的小信号叠层电感当 2A 降压功率电感用导致饱和"],
        "sources": [{"title": "立创商城 C285712 商品页", "url": "https://item.szlcsc.com/271017.html"}],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C25804", "name": "10kΩ 1% 0603 电阻", "category": "电阻", "package": "0603", "footprint": "0603",
        "manufacturer": "UNI-ROYAL(厚声)", "value": "10kΩ",
        "description": "10kΩ ±1% 100mW 0603 厚膜电阻（0603WAF1002T5E），常用于上拉/下拉与分压。",
        "template_values": ["10k"], "template_kinds": ["电阻"], "used_in_templates": [],
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "electrical": {"r": "10kΩ", "tol": "1%", "p": "0.1W"},
        "typical_application": ["开集电极/开漏输出上拉（如 LM393 OUT、I2C 总线）、基极/栅极下拉、反馈分压。"],
        "external_components": [],
        "design_rules": ["开集电极比较器/开漏总线必须外接上拉电阻才能输出高电平。"],
        "common_mistakes": ["忘记给开漏输出加上拉电阻导致输出永远为低"],
        "sources": [{"title": "立创商城 C25804 商品页", "url": "https://item.szlcsc.com/26547.html"}],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C129303", "name": "22uF 25V 0805 MLCC 电容", "category": "电容", "package": "0805", "footprint": "0805",
        "manufacturer": "FH(风华)", "value": "22uF",
        "description": "22uF ±20% 25V X5R 陶瓷电容（0805X226M250NT），可作电源输入/输出储能滤波。",
        "template_values": ["22uF"], "template_kinds": ["电容"], "used_in_templates": [],
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "electrical": {"c": "22uF", "v": "25V", "dielectric": "X5R"},
        "typical_application": ["MT2492 等 DC-DC 降压输入 C1 或输出 C2（低 ESR 陶瓷电容）。"],
        "external_components": [],
        "design_rules": ["选择电容额定电压应高于最高工作电压（含余量），12V 输入选 25V 耐压。"],
        "common_mistakes": ["用高压电解大电容替代陶瓷低 ESR 电容或耐压不足导致击穿"],
        "sources": [{"title": "立创商城 C129303 商品页", "url": "https://item.szlcsc.com/140589.html"}],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C596326", "name": "22nF 0603 X7R 电容", "category": "电容", "package": "0603", "footprint": "0603",
        "manufacturer": "YAGEO(国巨)", "value": "22nF",
        "description": "22nF ±20% 25V X7R 陶瓷电容（CC0603MRX7R8BB223），常用于同步降压自举电容。",
        "template_values": ["22nF"], "template_kinds": ["电容"], "used_in_templates": [],
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "electrical": {"c": "22nF", "v": "25V", "dielectric": "X7R"},
        "typical_application": ["MT2492 自举电容 C3：跨接在 BS 与 SW 之间。"],
        "external_components": [],
        "design_rules": ["自举电容两端分别接 BS 和 SW，形成浮动电源，不能直接接地。"],
        "common_mistakes": ["把自举电容当普通旁路电容接到 GND"],
        "sources": [{"title": "立创 SMT C596326 商品页", "url": "https://www.jlc-smt.com/lcsc/detail/C596326.html"}],
        "confidence": "high", "updated": "2026-12-31",
    },
    {
        "lcsc": "C23186", "name": "5.1kΩ 1% 0603 电阻", "category": "电阻", "package": "0603", "footprint": "0603",
        "manufacturer": "UNI-ROYAL(厚声)", "value": "5.1kΩ",
        "description": "5.1kΩ ±1% 0603 电阻，USB Type-C 受电设备 CC1/CC2 下拉专用经典阻值。",
        "template_values": ["5.1k"], "template_kinds": ["电阻"], "used_in_templates": [],
        "pins": {"1": {"name": "端子1", "role": "passive"}, "2": {"name": "端子2", "role": "passive"}},
        "electrical": {"r": "5.1kΩ", "tol": "1%"},
        "typical_application": ["USB Type-C UFP（受电设备）CC1、CC2 各自通过一个 5.1kΩ 电阻独立下拉到 GND（不可共用一个电阻）。"],
        "external_components": [],
        "design_rules": ["Type-C 受电端 CC1 与 CC2 必须各自独立 5.1k 下拉，不能串联或共用一颗。"],
        "common_mistakes": ["漏接 CC 下拉电阻导致 C-to-C 线无法输出 5V"],
        "sources": [{"title": "立创商城 C23186 商品列表", "url": "https://list.szlcsc.com/catalog/439.html"}],
        "confidence": "high", "updated": "2026-12-31",
    },
]


def main():
    for c in NEW:
        (KB / f"{c['lcsc']}.json").write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")

    idx_p = KB / "index.jsonl"
    rows = [json.loads(l) for l in idx_p.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_lcsc = {r["lcsc"]: r for r in rows}
    for c in NEW:
        by_lcsc[c["lcsc"]] = {
            "lcsc": c["lcsc"], "name": c["name"], "category": c["category"],
            "footprint": c["footprint"], "value": c["value"], "description": c["description"],
            "confidence": c["confidence"], "sources": len(c.get("sources") or []),
        }
    idx_p.write_text("\n".join(json.dumps(by_lcsc[k], ensure_ascii=False) for k in sorted(by_lcsc)) + "\n", encoding="utf-8")

    fam_p = KB / "families.json"
    fams = json.loads(fam_p.read_text(encoding="utf-8"))
    fams.update({
        "dcdc": {"name": "DC-DC 开关降压电源", "rules": [
            "降压拓扑（Buck）：输入电容靠近 VIN，开关管 SW 节点经电感到 VOUT，反馈 FB 接输出分压中点。",
            "自举电容接在 BS 与 SW 之间；反馈公式 Vout=Vref*(1+R1/R2)，Vref 必须查手册。",
            "同步降压内置续流 MOSFET 无需外接肖特基；异步降压需加肖特基续流二极管。",
            "PCB 上 FB 分压远离 SW 功率回路，输入/输出电容回路面积最小化。",
        ]},
        "comparator": {"name": "模拟比较器", "rules": [
            "LM393 输出为集电极开路（开集），必须接上拉电阻到电源才能输出高电平。",
            "供电脚 VCC 与 GND 之间就近放 100nF 去耦电容。",
            "未使用的比较器通道输入不能悬空：把 IN+ 接到高于 IN- 的静态电平（如 IN+ 接中点参考、IN- 接 GND）使输出保持关断，OUT 可悬空。",
            "输入信号电压须落在共模输入范围内（含 GND，上限一般 VCC-1.5V）。",
        ]},
        "mosfet": {"name": "MOSFET 场效应管", "rules": [
            "先确认 N 沟道还是 P 沟道，以及封装脚号（AO3401A 为 1=G,2=S,3=D）。",
            "PMOS 体二极管电流方向 D→S；作高边防反接时 D 接输入、S 接负载，G 经电阻下拉到 GND。",
            "栅源电压 |Vgs| 不得超过手册绝对最大额定值（AO3401A 仅 ±12V）。",
        ]},
        "transistor": {"name": "三极管 BJT 驱动", "rules": [
            "SOT-23 S8050(C2146) 为 1=B,2=E,3=C，换料号/厂牌必须重查手册引脚排列。",
            "NPN 低边驱动：E 接地，负载接 VCC 与 C 之间，B 经限流电阻接控制信号并加 10k 下拉。",
            "驱动继电器/蜂鸣器等感性负载时，线圈两端必须反并联续流二极管（阴极接 VCC）。",
        ]},
        "usb_uart": {"name": "USB 转串口与 USB-C", "rules": [
            "CH340C 的 UD+/UD- 直连 USB D+/D-（不串电阻），5V 供电时 V3 接 0.1uF 到 GND、3.3V 供电时 V3 接 VCC。",
            "CH340C 内置晶振，XI(7) 脚必须悬空；普通 TTL 串口 R232 接地。",
            "Type-C 母座受电端 CC1、CC2 必须各接一颗独立 5.1kΩ 下拉到 GND（不能共用一个电阻），否则 C-to-C 线无 5V。",
        ]},
    })
    fam_p.write_text(json.dumps(fams, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"KB 卡片更新完成，当前卡片总数 {len(by_lcsc)}，分类族 {len(fams)}")


if __name__ == "__main__":
    main()
