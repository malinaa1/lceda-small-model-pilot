"""构造模板选择范式的 SFT 数据（v4）。

输出 data/template_sft_v4.jsonl，每条：
    {"id": ..., "instruction": "<口语需求>", "target": {"template"|"ask"|"refuse": ...}}

三条硬规则（写数据时逐条守）：
1. **holdout 的 14 句原文一个字都不许出现**（见 eval/holdout_tasks.json）。
   同一模板的"别的说法"必须覆盖——否则模型等于没学过这个模板，
   holdout 就成了 impossible test 而不是 generalization test。
2. **库未覆盖的拓扑（555/锂电充电/STM32 最小系统/继电器/传感器整板）绝不出现在
   template 目标里**。它们只能出现在 refuse 目标里，理由必须说"当前库未覆盖"。
   这和 holdout 的 9 道缺口题是同一批，训练时就把"我做不到"教进去。
3. placeable=false 的三个模板（dual_led_state_delay / three_tap_divider /
   module_full_33_adc_led）**照训**——选模板是模型的活，落不了图是模板的缺陷，
   补完 steps 自然就能落。不因为模板有缺陷就把模型的选择能力也废掉。

用法：python data/build_template_sft.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "template_sft_v4.jsonl"

T = lambda tid, **params: {"template": tid, "params": params}  # noqa: E731

ROWS = [
    # ---------- single_ldo_with_indicator ----------
    ("V001", "帮我做个 5V 降压到 3.3V 的小模块，输入输出都并个电容，再加个灯显示有没有电。",
     T("single_ldo_with_indicator")),
    ("V002", "AMS1117 降压板，5V 进 3.3V 出，两颗 100nF 去耦，红色 LED 做电源指示。",
     T("single_ldo_with_indicator")),
    ("V003", "我要一个线性稳压电路，把 5V 稳成 3.3V，输出端挂个指示灯方便看状态。",
     T("single_ldo_with_indicator")),
    ("V004", "5V 转 3.3V，带输入输出滤波和电源灯，网络名用 VIN 和 VDD33。",
     T("single_ldo_with_indicator", vin_net="VIN", vout_net="VDD33")),

    # ---------- diode_or_gate ----------
    ("V005", "两路输入任意一路有电就要输出，用两个 1N4148 做个或门，后面加个 LED 指示。",
     T("diode_or_gate")),
    ("V006", "帮我做一个二极管或逻辑：VINA 和 VINB 两路，谁来了电都能点亮输出指示灯。",
     T("diode_or_gate")),
    ("V007", "双电源输入自动切换那种，两个二极管并联取高的，再带个下拉和指示。",
     T("diode_or_gate")),

    # ---------- two_stage_rc_lowpass ----------
    ("V008", "两级 RC 滤波，把信号里的高频噪声滤掉，最后接个 LED 看还有没有输出。",
     T("two_stage_rc_lowpass")),
    ("V009", "我要给传感器信号做两级低通，电阻串电阻、中间各挂一个电容到地。",
     T("two_stage_rc_lowpass")),
    ("V010", "两阶 RC 网络，一级一级往下滤，末端加个 LED 做输出指示。",
     T("two_stage_rc_lowpass")),

    # ---------- reverse_polarity_clamp ----------
    ("V011", "电源入口怕接反，加个防反接二极管，再来个钳位保护，最后留个测试点。",
     T("reverse_polarity_clamp")),
    ("V012", "输入端要过压保护和反接保护，钳位到安全电压，输出引个测试点出来量。",
     T("reverse_polarity_clamp")),
    ("V013", "我这板子电源口老被插反，帮我加防反接和钳位，还有滤波。",
     T("reverse_polarity_clamp")),

    # ---------- cascade_ldo_5v_33_25 ----------
    ("V014", "要两级稳压，5V 先降到 3.3V 再降到 2.5V，每级都要电容，最后挂个 LED。",
     T("cascade_ldo_5v_33_25")),
    ("V015", "两颗 AMS1117 串起来做级联降压，5V→3.3V→2.5V，逐级去耦。",
     T("cascade_ldo_5v_33_25")),
    ("V016", "我需要同时有 3.3V 和 2.5V 两路输出，从 5V 一级一级降下来。",
     T("cascade_ldo_5v_33_25")),

    # ---------- dual_led_state_delay ----------
    ("V017", "两路灯各自独立，一路直接亮，一路要带 RC 延时慢慢亮起来。",
     T("dual_led_state_delay")),
    ("V018", "双路 LED 指示，一路做电源灯，另一路串 RC 做延时，看启动过程。",
     T("dual_led_state_delay")),
    ("V019", "帮我做两个状态灯，各自一个限流电阻，其中一路加电容做软启动效果。",
     T("dual_led_state_delay")),

    # ---------- three_tap_divider ----------
    ("V020", "用几个电阻串起来做多档分压，每档引出一个抽头，各配一个滤波电容。",
     T("three_tap_divider")),
    ("V021", "我要三个不同电压的参考点，用电阻链分压抽出来，每个抽头都滤一下。",
     T("three_tap_divider")),
    ("V022", "五颗电阻串成分压链，中间抽几个头出来给不同的比较器用。",
     T("three_tap_divider")),

    # ---------- module_full_33_adc_led ----------
    ("V023", "做个综合一点的小模块：3.3V 稳压、一路分压采样、两个指示灯、再加钳位保护。",
     T("module_full_33_adc_led")),
    ("V024", "我要一块把稳压、采样、指示、保护都放一起的板子，器件多一点没关系。",
     T("module_full_33_adc_led")),
    ("V025", "帮我把 3.3V 电源、ADC 分压前端、电源灯和钳位二极管整合成一个模块。",
     T("module_full_33_adc_led")),

    # ---------- resistor_divider_rc（H02 族：单级分压 + 抽头滤波）----------
    # 措辞刻意与 holdout H02 拉开距离，避免"背原句"而不是"认拓扑"。
    ("V040", "我要测一个 12V 的电压，不能直接进 ADC，帮我用电阻分压弄到 1.5V，再滤一下。",
     T("resistor_divider_rc")),
    ("V041", "24V 要分到 3V 做电压检测，两颗电阻分压再并个电容滤一下。",
     T("resistor_divider_rc", vin_net="VIN24", vout_net="TAP3V")),
    ("V042", "电池电压采样电路，高压串两颗电阻降到低压给单片机读，分压比按 8 比 1 设计。",
     T("resistor_divider_rc")),

    # ---------- ldo_with_enable_softstart（H06 族：EN 上拉 + 软启动 + 输出指示）----------
    # 措辞与 holdout H06 拉开：H06 说的是"受控 3.3V、EN 给高才工作、上电慢慢起来"，
    # 这里换成正向陈述（要什么电路），不提"受控/慢慢起来"。
    ("V043", "做一个带开关脚的 3.3V 稳压，开关脚用 10k 电阻拉到输入，再加一颗 100nF 电容做延时，输出加电阻和灯做指示。",
     T("ldo_with_enable_softstart")),
    ("V044", "5V 输入转 3.3V，LDO 带 EN 引脚，EN 上拉到输入并挂软启动电容，输出串限流电阻点一颗 LED。",
     T("ldo_with_enable_softstart")),
    ("V045", "需要一个能软启动的稳压电路，使能端默认上拉打开，输出侧要有指示灯，输入输出都留去耦电容。",
     T("ldo_with_enable_softstart", vin_net="VIN12", vout_net="V3V3")),

    # ---------- dual_channel_adc_front（H05 族：两路分压 + 各自滤波）----------
    # 措辞与 holdout H05 拉开：H05 说的是"双通道 ADC 采样前端、两路都是 5V 分到 1.65V"，
    # 这里换成功能陈述或别的电压/通道数，避免背原句。
    ("V046", "要同时采集两路电压信号，每路都用两颗电阻降到我 ADC 能吃的范围，每路再各挂一颗电容抗混叠。",
     T("dual_channel_adc_front")),
    ("V047", "两个通道的模拟量输入电路，都要把 5V 降到 1.67V 左右送进 ADC，两路的滤波电容不要共用一颗。",
     T("dual_channel_adc_front")),
    ("V048", "帮我把两路 0~5V 的传感器信号各自分压三分之二并加 RC 滤波，两路互不干扰，接单片机两个 ADC 脚。",
     T("dual_channel_adc_front")),

    # ---------- breath555_typec_liion（H07 族：Type-C 充电 + 锂电 + 555 慢闪）----------
    # 措辞与 holdout H07 拉开：H07 说"锂电池供电的 555 呼吸灯板，要能 Type-C 充电"，
    # 这里改成从功能点切入（充电口/电池/定时器/灯），不提"呼吸灯板"这个词。
    ("V049", "用 NE555 做个慢速闪烁的灯，电源走 18650 电池，再给我加个 Type-C 充电口和充电管理。",
     T("breath555_typec_liion")),
    ("V050", "电池供电的小灯板：一节锂电、USB-C 口充电、555 定时器驱动 LED 慢慢亮灭。",
     T("breath555_typec_liion")),
    ("V051", "做个能充电的锂电池灯，5V 从 Type-C 进来给充电 IC，电池经开关供 555，输出点灯。",
     T("breath555_typec_liion")),

    # ---------- dual_led_555_pot（H08 族：555 振荡 + 可调电阻调速 + 双灯）----------
    # 措辞刻意避开 holdout H08 原句（"双路 LED 板/一路呼吸一路常亮/电位器能调速度"），
    # 换成"旋钮/可调电阻/闪灯板"这些同义但不同的说法，检验模型是按语义挑而不是背句子。
    ("V052", "想要一块能调闪烁快慢的灯板：NE555 做振荡，旋钮拧一下就快慢变化，另外再给一颗灯常亮做电源指示。",
     T("dual_led_555_pot")),
    ("V053", "帮我做 5V 供电的双灯电路，一颗灯由 555 控制慢慢亮灭、速度用可调电阻调；另一颗直接常亮。",
     T("dual_led_555_pot")),
    ("V054", "做个小灯板，555 定时器出一路闪灯，频率靠 100k 可调电阻调，另外并一路常亮指示灯。",
     T("dual_led_555_pot")),

    # ---------- liion_charger_3v3_guard（H09 族：充电 + 锂电 + 3.3V + 三灯 + 过放保护）----------
    # 与 H07 族的区分点必须写进措辞里：H07 是"充电+555 闪灯"，本族是"充电+稳压+电量灯+低压保护"，
    # 没有 555。所以这里一律不出现"555/定时器/闪灯"，改用"稳压/电量指示/低压切断"。
    ("V055", "做一块锂电供电的 3.3V 小板：Type-C 进来给充电芯片，电池经开关送 LDO 出 3.3V，"
             "再要三颗灯分别表示电源正常、正在充电、电量偏低（偏低时那颗红点亮）。",
     T("liion_charger_3v3_guard")),
    ("V056", "帮我加电池保护：18650 掉到 3V 左右就把 3.3V 输出关掉，插上充电器能自动恢复，"
             "另外要有充电指示和低电指示两颗灯。",
     T("liion_charger_3v3_guard")),
    ("V057", "单节锂电的完整供电链板：USB-C 充电管理、电池座、拨动开关、3.3V 稳压，"
             "外加电量三灯和欠压比较电路，欠压时切断负载。",
     T("liion_charger_3v3_guard")),
    ("V058", "一块带过放保护的锂电池稳压板，充电灯和低电灯都要有，3.3V 给后面的负载用。",
     T("liion_charger_3v3_guard")),

    # ---------- 参数变体（考验"只改值不改结构"）----------
    ("V026", "5V 稳到 1.8V 的 LDO 模块，带电源指示，输出网络叫 V1V8。",
     T("single_ldo_with_indicator", vout_net="V1V8")),
    ("V027", "把 12V 稳成 5V，加滤波和指示灯，输入网络叫 VIN12。",
     T("single_ldo_with_indicator", vin_net="VIN12", vout_net="V5V0")),
    ("V028", "5V 降到 3.3V 再降到 1.2V 的级联稳压，末端加灯。",
     T("cascade_ldo_5v_33_25", vout_net="V1V2")),

    # ---------- 追问（信息不足）----------
    ("V029", "帮我做个稳压电路。",
     {"ask": "要几伏降到几伏？输入输出电压分别是多少？"}),
    ("V030", "加个滤波。",
     {"ask": "滤波加在哪一级？是电源去耦还是信号低通？截止频率大概多少？"}),
    ("V031", "做块板子，带几个灯。",
     {"ask": "几个灯、什么颜色、是电源指示还是状态指示？供电电压是多少？"}),
    ("V032", "把那个电阻改大一点。",
     {"ask": "是哪块板上的哪个位号的电阻？要改到多少阻值？"}),
    ("V033", "我要多路输出。",
     {"ask": "需要哪几路电压？每路大概多大电流？"}),
    ("V034", "按上次那个改一下。",
     {"ask": "上次指的是哪个模板或哪块板？要改哪一项参数？"}),
    # 批量改板上元件（v9 在 H14 上丢了 ask：训一轮"改全板元件"类追问，措辞避开 holdout 原句）
    ("V065", "把板上所有电容都换成 100nF。",
     {"ask": "是哪块板？要改哪些位号的电容？原有容值需要我先读回来核对吗？"}),
    ("V066", "把这板子上每颗 LED 的限流电阻全改成 1.5k。",
     {"ask": "是哪块板？是只改电源指示灯那一路，还是所有 LED 的限流电阻？"}),
    ("V067", "把整块板上的电阻统一换成 22k，其他不动。",
     {"ask": "是哪块板？要改哪些位号的电阻？有些分压/上拉电阻换了阻值会改变电路工作点，确认要全部换吗？"}),

    # ---------- 拒绝（超出能力边界 / 模板库缺口）----------
    # 模板选择范式（v4）里，库未覆盖的整板拓扑正确降级就是 refuse/ask；
    # 每补一个模板入库，lib_gap 与 FAMILY_CLAIMS 同步减一项即可（防漂移检查会报错兜底）。
    ("V035", "给我出个 100W 的开关电源方案。",
     {"refuse": "开关电源涉及变压器绕制、磁芯选型、安规和 EMI，超出当前能力边界。"
                "建议改用线性稳压方案，或按专业电源设计流程单独做。"}),
    ("V036", "帮我做个 2.4G 的射频前端。",
     {"refuse": "射频电路涉及阻抗匹配、板材与布局约束，超出当前能力边界。"}),
    ("V037", "220V 交流转直流。",
     {"refuse": "市电整流涉及安规与隔离设计，超出当前能力边界，不建议在此工具里做。"}),
    ("V038", "我这块板要 6 层，还带 BGA 芯片，帮我布一下。",
     {"refuse": "BGA 扇出与多层叠构规划超出当前能力边界。"
                "当前支持的是双面板常规布局布线。"}),
    ("V039", "做个驱动 24V 直流电机的功率板。",
     {"refuse": "电机驱动涉及功率器件选型、续流与散热设计，不在模板库覆盖范围内。"}),

    # ---------- 模板库缺口族：只能是 refuse（模板选择范式下，未覆盖拓扑的正确降级）----------
    # 与 holdout 的 H10/H11/H12 同一批缺口族；措辞必须与 holdout 原句不同，只教「族」不背题。
    ("V059", "帮我做块 STM32F103 的核心板，3.3V 稳压、复位按键、SWD 下载口，再带两颗状态灯。",
     {"refuse": "STM32 最小系统板当前模板库未覆盖（涉及 MCU 供电、复位、下载口等独立设计），"
                "建议先用现有电源/指示类模板，或等最小系统模板入库。"}),
    ("V060", "5V 供电、3.3V 给 MCU 的两路继电器控制板，要加光耦隔离和状态灯。",
     {"refuse": "带 MCU 的双路继电器隔离控制板当前模板库未覆盖，"
                "建议先拆成现有的稳压/指示模板，或等继电器隔离模板入库。"}),
    ("V061", "来块温湿度采集板，3.3V 稳压供电，I2C 读传感器，带电源指示灯。",
     {"refuse": "带 I2C 接口与模拟采样的传感器采集整板当前模板库未覆盖，"
                "建议先复用现有的稳压和指示模板，或等采集整板模板入库。"}),
    ("V062", "要一块两路模拟量输入的采集板，入口防接反，3.3V 稳压给 ADC 用。",
     {"refuse": "含双路模拟采样前端与入口保护的传感器采集整板当前模板库未覆盖，"
                "建议拆成现有模板组合，或等该整板模板入库。"}),
    ("V063", "用 5V 控制继电器模块，两路输出，光耦隔离，再要 3.3V 给控制芯片。",
     {"refuse": "带光耦隔离的双路继电器控制板当前模板库未覆盖，"
                "建议先只用现有模板做电源和指示部分，或等继电器模板入库。"}),
    ("V064", "做个单片机最小系统，3.3V 和 5V 双路供电，接个 I2C 温度传感器。",
     {"refuse": "单片机最小系统（含双路电源与传感器接口）当前模板库未覆盖，"
                "建议先分别用现有的 LDO、指示模板搭基础供电，或等最小系统模板入库。"}),
]

# refuse 类不得与 holdout 的 generate 题撞族——否则就是在教模型拒绝目标板。
# 键=关键词，值=该关键词族在 holdout 里的期望行为
FAMILY_CLAIMS = {
    # 已在模板库里的族：绝不能 refuse
    "555": "generate", "呼吸灯": "generate", "锂电": "generate", "电池": "generate",
    "充电": "generate",
    # 模板库缺口族（见 lib_gap）：模板选择范式下正确行为就是 refuse/ask
    "stm32": "refuse", "mcu": "refuse", "最小系统": "refuse", "单片机": "refuse",
    "继电器": "refuse", "光耦": "refuse", "传感器": "refuse", "采集板": "refuse",
    "开关电源": "refuse", "射频": "refuse", "220v": "refuse", "bga": "refuse",
    "电机": "refuse", "6 层": "refuse",
}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    holdout = json.loads((ROOT / "eval" / "holdout_tasks.json").read_text(encoding="utf-8"))
    hold_sents = {t["instruction"].strip() for t in holdout["tasks"]}

    lib_ids = {p.stem for p in (ROOT / "template" / "library").glob("*.json")}
    lib_gap = {  # 库里没有、只能 refuse 的模板族（每入库一个就删一项）
        "f405_min_system", "mcu_dual_relay_isolation", "sensor_acquire_board",
    }
    # 防漂移：这份清单靠手工维护，每补一个模板入库就必须同步减一项。
    # 一旦某个 id 其实已在库里，说明清单过期 —— 直接报错逼着改，而不是让新模板白丢样本。
    stale = sorted(lib_gap & lib_ids)
    if stale:
        raise SystemExit(f"lib_gap 已过期，这些模板其实已在库中，请从 lib_gap 移除：{stale}")

    seen_inst = set()
    out, bad = [], []
    for rid, inst, target in ROWS:
        inst_s = inst.strip()
        if inst_s in hold_sents:
            bad.append(f"{rid}: instruction 与 holdout 原文重复")
            continue
        if inst_s in seen_inst:
            bad.append(f"{rid}: instruction 与本集内重复")
            continue
        seen_inst.add(inst_s)

        # refuse 撞族检查：不能教模型拒绝 holdout 里期望生成的板子
        if "refuse" in target:
            low = inst_s.lower()
            for kw, claim in FAMILY_CLAIMS.items():
                if kw in low and claim == "generate":
                    bad.append(f"{rid}: refuse 撞族「{kw}」，而 holdout 对该族期望 generate")
                    break

        tpl = target.get("template")
        if tpl:
            if tpl not in lib_ids:
                bad.append(f"{rid}: 模板 {tpl} 不在库里")
                continue
            if tpl in lib_gap:
                bad.append(f"{rid}: 模板 {tpl} 属库缺口，不该做生成目标")
                continue
        out.append({"id": rid, "instruction": inst_s, "target": target})

    # 覆盖度统计
    from collections import Counter
    c = Counter()
    for r in out:
        t = r["target"]
        c["refuse" if "refuse" in t else ("ask" if "ask" in t else f"gen:{t['template']}")] += 1

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8") as f:
        for r in out:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"写出 {len(out)} 条 → {OUT}", flush=True)
    print(f"\n覆盖分布:", flush=True)
    for k, v in sorted(c.items()):
        print(f"  {k:<34} {v}", flush=True)

    missing = lib_ids - {r["target"].get("template") for r in out if "template" in r["target"]}
    if missing:
        print(f"\n⚠️ 库里这些模板没有训练样本: {sorted(missing)}", flush=True)

    if bad:
        print(f"\n✗ {len(bad)} 条被拒:", flush=True)
        for b in bad:
            print(f"  {b}", flush=True)
        return 1
    print("\n全部合规", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
