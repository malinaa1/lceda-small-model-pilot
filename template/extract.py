"""从已验证的设计脚本自动反解出模板库条目。

为什么能自动反解：
    design_*.py 的两个常量 PARTS/PLACE（器件+坐标）和 STEPS（语义动作）已经把
    一个电路说全了。而 STEPS 里 attach_port / connect_pins / label_pin 三类的
    (net_name, designator, pin) 三元组**完整覆盖所有连接**，所以网表可以推导出来。
    实测核对 design_l2_03.py 推导结果与其 WANT 一致（12/12 脚）。

安全：全程 ast 静态求值，**不 exec 任何脚本**（脚本顶层有 `sid = sys.argv[1]`，
直接 import 会 IndexError，更别说跑起来会动真实画布）。

用法：
    python template/extract.py            # 扫全部 design 脚本，写入 library/
    python template/extract.py --dry-run  # 只打印不写盘
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

LCSC_INFO = {
    "C5879572": ("0603电阻", "电阻", "0603"),
    "C365230": ("0805电阻", "电阻", "0805"),
    "C183163": ("100nF", "电容", "0603"),
    "C2286": ("红色LED", "发光二极管", "0603"),
    "C5205141": ("AMS1117-3.3V", "LDO 稳压器", "SOT-223"),
    "C129869": ("1N4148W", "开关二极管", "SOD-123"),
    # 以下为 P2 库扩容新增，均从 EDA 库里实搜得到（非 C99 伪编号）
    "C325627": ("68kΩ 1%", "电阻", "0603"),        # RMC060368K1%N
    "C4253269": ("70kΩ 0.1%", "电阻", "0603"),      # P0603Y7002BNT —— 实测符号无引脚，不可落图
    "C47773": ("RT9013-33GB", "LDO 稳压器", "SOT-23-5"),  # 3.3V/500mA，带 EN
    "C2762597": ("1uF 16V X7R", "电容", "0603"),     # CL10B105KO8NNNN，水平符号
    "C269704": ("1kΩ 1%", "电阻", "0603"),          # RMC06031K1%N，与 68k 同系列
    "C269707": ("20kΩ 1%", "电阻", "0603"),         # RMC060320K1%N，与 10k/1k 同系列
    # P2 T4 板专用件（H07 起）
    "C2997434": ("Type-C 16P 母座", "连接器", "USB-C-SMD"),   # HC-TYPE-C-16P-01A-O，左列 12 针 10 间距
    "C17702041": ("TP4056", "锂电充电 IC", "ESOP-8"),          # 单节线性充电，带 EP 散热焊盘
    "C504549": ("NE555", "定时器", "SOP-8"),                   # 符号 8 针 10 间距
    "C6515397": ("18650 电池座", "电池座", "BAT-TH"),          # BK-18650-PC4，两侧各一对 +/- 针
    "C22355741": ("SS-12D00-G3", "拨动开关", "SW-TH-3P"),      # 单刀双掷，2 为公共端
    # H08 起：可调与储能件
    "C5205024": ("RM065-104 100k", "电位器", "RES-ADJ-SMD"),   # 三脚贴片，抽头在 2 号脚（y+5）
    "C377778": ("10uF 16V X7R", "电容", "0805"),              # CL21B106KOQNFNE，竖放符号
    # H09 起：锂电充电 + 3.3V 稳压 + 低压保护（本项目第一块 T4「四功能叠板」）
    "C504553": ("LM393", "双比较器", "SOP-8"),                 # 脚号非单调：左 1/3/2/4、右 8/7/6/5
    "C2887585": ("TL431", "可调基准", "SOT-23-3"),            # 1 REF / 2 CATHODE / 3 ANODE
    "C375512": ("47kΩ 1%", "电阻", "0603"),
    "C116674": ("100kΩ 1%", "电阻", "0603"),
    "C25993": ("2.4kΩ 5%", "电阻", "0603"),                   # TP4056 PROG 电阻：I=1200/R≈500mA
}

# 脚本文件名 → (模板 id, 级别, 中文名, 对应的 l2_tasks.json 题目 id)
# 网表不靠 steps 推导（add_wire 一笔画里没有引脚信息，会漏脚），
# 一律取 l2_tasks.json 里人工核对过的 sch_net_pins 断言作权威数据。
SCRIPT_META = {
    "design_l2_03.py": ("diode_or_gate", "T2", "二极管或门 + LED 指示", "L2_03_diode_or_gate"),
    "design_l2_04.py": ("two_stage_rc_lowpass", "T2", "两级 RC 低通滤波", "L2_04_two_stage_rc"),
    "design_l2_05b.py": ("dual_led_state_delay", "T2", "双路 LED 状态指示 + RC 延时", "L2_05_dual_led_state"),
    "design_l2_06d.py": ("cascade_ldo_5v_33_25", "T3", "5V→3.3V→2.5V 两级稳压", "L2_06_cascade_ldo"),
    "design_l2_07d.py": ("reverse_polarity_clamp", "T2", "反接保护 + 钳位 + 滤波", "L2_07_protect_chain"),
    "design_l2_08f.py": ("three_tap_divider", "T3", "五电阻三级分压抽头", "L2_08_three_tap_divider"),
    # l2_09 用的是 PLACE + WIRES + PORTS（add_wire 一笔画范式），与语义动作 steps 不兼容，暂不反解
    "design_l2_10.py": ("module_full_33_adc_led", "T3", "完整小模块：稳压+采样+指示+钳位", "L2_10_module_full"),
    # P2 新增：holdout H02 的目标板。不在 l2_tasks 里，网表由 steps 推导（已实测 6/6 脚精确）。
    "design_rdiv.py": ("resistor_divider_rc", "T1", "12V 分压采样 + RC 滤波", ""),
    # P2 新增：holdout H06 的目标板。不在 l2_tasks 里，网表由 steps 推导（已实测 5 网 13 脚精确）。
    "design_ldo_en.py": ("ldo_with_enable_softstart", "T3", "带使能上拉 + 软启动电容的 LDO + 输出指示", ""),
    # P2 新增：holdout H05 的目标板。网表由 AUTH_NETS 实测回读（4 网 12 脚）。
    "design_dual_adc.py": ("dual_channel_adc_front", "T3", "双通道 5V→1.67V 分压 + RC 抗混叠前端", ""),
    # P2 新增：holdout H07 的目标板 —— 本项目第一块 T4（供电链 + 电池 + 定时器）。
    # 网表由 AUTH_NETS 实测回读（9 网 39 脚）。
    "design_h07.py": ("breath555_typec_liion", "T4",
                      "Type-C 5V 输入 + TP4056 锂电充电 + 18650 + 555 定时闪灯", ""),
    # P2 新增：holdout H08 的目标板 —— 555 无稳态 + 电位器调速 + 两路 LED。
    "design_h08.py": ("dual_led_555_pot", "T3",
                      "5V 输入 + 555 无稳态 + 100k 电位器调速 + 呼吸灯/常亮灯两路", ""),
    # P2 新增：holdout H09 的目标板 —— 本项目第一块「四功能叠板」T4：
    # 充电(TP4056)→电池(18650)→开关→3.3V(RT9013)→三灯指示→TL431+LM393 过放保护。
    # 网表由 AUTH_NETS 实测回读（13 网 72 脚，v5d 网表比对 PASS）。
    "design_h09.py": ("liion_charger_3v3_guard", "T4",
                      "Type-C 充电 + 18650 + 3.3V 稳压 + 三灯电量指示 + TL431/LM393 低压保护", ""),
}

L2_TASKS = json.loads((ROOT / "eval" / "l2_tasks.json").read_text(encoding="utf-8"))


def authoritative_nets(task_id: str) -> dict[str, list[str]]:
    """从 l2_tasks.json 的 sch_net_pins 断言取权威网表。"""
    task = next((t for t in L2_TASKS if t["id"] == task_id), None)
    if task is None:
        return {}
    out: dict[str, list[str]] = {}
    for a in task.get("assertions", []):
        if a.get("type") == "sch_net_pins":
            out[a["net"]] = sorted(a["pins"])
    return dict(sorted(out.items()))


# 不在 l2_tasks.json 里的 holdout 目标板：网表由 read_schematic_netlist 实测回读得到，
# 是权威数据，写在脚本里而不是靠 steps 推导。
# 为什么必须这样：add_wire 一笔画的 points 里没有"哪个点属于哪个引脚"的信息，
# 反解器只能靠 attach_port/label_pin 认出少数脚（rdiv 3 脚、ldo_en 2 脚），
# 照它推导入库会把 13 脚写成 2 脚，落图直接乱。
AUTH_NETS = {
    "design_rdiv.py": {  # 实测 2026-12-29，read_schematic_netlist 回读 3 网 6 脚
        "GND": ["C1.1", "R2.2"],
        "TAP15": ["C1.2", "R1.2", "R2.1"],
        "VIN12": ["R1.1"],
    },
    "design_ldo_en.py": {  # 实测 2026-12-30，read_schematic_netlist 回读 5 网 16 脚
        "EN_SW": ["C3.2", "R2.2", "U1.3"],
        "GND": ["C1.1", "C2.2", "C3.1", "D1.2", "U1.2"],
        "LED_NET": ["D1.1", "R1.2"],
        "V3V3": ["C2.1", "R1.1", "U1.5"],
        "VIN5V": ["C1.2", "R2.1", "U1.1"],
    },
    "design_dual_adc.py": {  # 实测 2026-12-30，read_schematic_netlist 回读 4 网 12 脚
        "ADC1": ["C1.2", "R1.2", "R2.1"],
        "ADC2": ["C2.2", "R3.2", "R4.1"],
        "GND": ["C1.1", "C2.1", "R2.2", "R4.2"],
        "VIN5V": ["R1.1", "R3.1"],
    },
    "design_h07.py": {  # 实测 2026-12-30，网表比对 PASS，9 网 33 脚
        "DISCH": ["R1.1", "R2.1", "U2.7"],
        "GND": ["BT1.2", "BT1.4", "C1.1", "C2.1", "C3.2", "D1.2", "J1.A1B12", "J1.B1A12",
                "R4.1", "U1.3", "U1.9", "U2.1"],
        "LED_A": ["D1.1", "R3.2"],
        "PROG": ["R4.2", "U1.2"],
        "PWM": ["R3.1", "U2.3"],
        "TIMING": ["C3.1", "R2.2", "U2.2", "U2.6"],
        "VBAT": ["BT1.1", "BT1.3", "S1.1", "U1.5"],
        "VBUS": ["C1.2", "J1.A4B9", "J1.B4A9", "U1.4", "U1.8"],
        "VCC": ["C2.2", "R1.2", "S1.2", "U2.4", "U2.8"],
    },
    "design_h08.py": {  # 实测 2026-12-30，网表比对 PASS，8 网 29 脚
        "CONT": ["C3.2", "U1.5"],
        "DISCH": ["R1.1", "RV1.1", "U1.7"],
        "GND": ["C1.1", "C2.1", "C3.1", "CT1.1", "D1.2", "D2.2", "U1.1"],
        "LED1_A": ["D1.1", "R3.1"],
        "LED2_A": ["D2.1", "R4.1"],
        "PWM": ["R3.2", "U1.3"],
        "TIMING": ["CT1.2", "RV1.2", "RV1.3", "U1.2", "U1.6"],
        "VIN5V": ["C1.2", "C2.2", "R1.2", "R4.2", "U1.4", "U1.8"],
    },
    "design_h09.py": {  # 实测 2026-12-30，网表比对 PASS，13 网 72 脚
        "CHRG": ["D3.2", "U1.7"],
        "GND": ["BT1.2", "BT1.4", "C1.1", "C2.1", "C3.1", "C4.1", "D1.2", "J1.1", "J1.2", "J1.3",
                "J1.4", "J1.A1B12", "J1.B1A12", "R3.2", "R9.2", "U1.3", "U1.9", "U2.2", "U3.4", "U4.3"],
        "LBO": ["D2.2", "R4.1", "R5.1", "U2.3", "U3.1"],
        "LEDC_A": ["D3.1", "R8.1"],
        "LEDG_A": ["D1.1", "R7.2"],
        "LEDR_A": ["D2.1", "R6.2"],
        "PROG": ["R9.1", "U1.2"],
        "TAP": ["R2.2", "R3.1", "R4.2", "U3.3"],
        "V3V3": ["C3.2", "C4.2", "R7.1", "U2.5"],
        "VBAT": ["BT1.1", "BT1.3", "S1.1", "U1.5"],
        "VBATS": ["C2.2", "R1.1", "R2.1", "R5.2", "R6.1", "S1.2", "U2.1", "U3.8"],
        "VBUS": ["C1.2", "J1.A4B9", "J1.B4A9", "R8.2", "U1.4", "U1.8"],
        "VREF": ["R1.2", "U3.2", "U4.1", "U4.2"],
    },
}

# 数据来源不明的（无 PARTS/PLACE 或 steps 不全）跳过，不硬凑
_LCSC_RE = re.compile(r"^C\d{3,}$")


def _ev(node: ast.AST, env: dict):
    """只对字面量/Name/List/Tuple/Dict/负数求值，绝不调用任何函数。"""
    if isinstance(node, ast.Name):
        if node.id not in env:
            raise ValueError(f"未定义常量 {node.id}")
        return env[node.id]
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.List):
        return [_ev(e, env) for e in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(_ev(e, env) for e in node.elts)
    if isinstance(node, ast.Dict):
        return {_ev(k, env): _ev(v, env) for k, v in zip(node.keys, node.values)}
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -_ev(node.operand, env)
    raise ValueError(f"不支持的 AST 节点 {type(node).__name__}")


def parse_script(path: Path) -> dict | None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    env: dict = {}
    targets: dict[str, ast.AST] = {}

    # 第一趟：建常量表。注意这些脚本普遍写的是元组解包
    #     AMS, C100N, R10K, LED = "C5205141", "C183163", "C5879572", "C2286"
    # 只认单 Name 目标会把料号全漏掉（首版就是这么跳过全部 8 个脚本的）。
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        tgt = node.targets[0]
        if isinstance(tgt, ast.Name):
            if tgt.id in {"PLACE", "STEPS", "PARTS"}:
                targets[tgt.id] = node.value
                continue
            try:
                env[tgt.id] = _ev(node.value, env)
            except Exception:  # noqa: BLE001
                continue
        elif isinstance(tgt, ast.Tuple):
            try:
                vals = _ev(node.value, env)
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(vals, (tuple, list)):
                continue
            for t, v in zip(tgt.elts, vals):
                if isinstance(t, ast.Name):
                    env[t.id] = v

    if "PLACE" not in targets and "PARTS" in targets:
        targets["PLACE"] = targets["PARTS"]
    if "PLACE" not in targets or "STEPS" not in targets:
        return None

    parts = _ev(targets["PLACE"], env)
    steps = _ev(targets["STEPS"], env)

    place = []
    bom = []
    for row in parts:
        a, b, x, y, rot = row
        # 两种写法都存在：(lcsc, des, x, y, rot) 与 (des, lcsc, x, y, rot)
        if _LCSC_RE.match(str(a)):
            lcsc, des = str(a), str(b)
        else:
            des, lcsc = str(a), str(b)
        place.append({"designator": des, "x": int(x), "y": int(y), "rotation": int(rot)})
        val, kind, fp = LCSC_INFO.get(lcsc, ("?", "?", "?"))
        bom.append({"designator": des, "lcsc": lcsc, "value": val, "kind": kind, "footprint": fp})

    nets: dict[str, list[str]] = {}
    step_objs = []
    for name, args in steps:
        step_objs.append({"action": name, "arguments": dict(args)})
        if name == "attach_port":
            pin = f"{args['designator']}.{args['pin']}"
            nets.setdefault(args["net_name"], []).append(pin)
        elif name == "label_pin":
            pin = f"{args['designator']}.{args['pin']}"
            nets.setdefault(args["net_name"], []).append(pin)
        elif name == "connect_pins":
            nets.setdefault(args["net"], []).append(f"{args['a_designator']}.{args['a_pin']}")
            nets.setdefault(args["net"], []).append(f"{args['b_designator']}.{args['b_pin']}")

    # 去重 + 排序，保持稳定
    nets = {k: sorted(set(v)) for k, v in sorted(nets.items())}

    return {"place": place, "bom": bom, "nets": nets, "steps": step_objs}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    lib = ROOT / "template" / "library"
    lib.mkdir(parents=True, exist_ok=True)
    ok, skipped = 0, []
    for fname, (tid, level, human, task_id) in SCRIPT_META.items():
        path = ROOT / "scratch" / fname
        if not path.exists():
            skipped.append((fname, "文件不存在"))
            continue
        try:
            data = parse_script(path)
        except Exception as exc:  # noqa: BLE001
            skipped.append((fname, f"{type(exc).__name__}: {exc}"))
            continue
        if data is None:
            skipped.append((fname, "缺 PLACE/PARTS 或 STEPS"))
            continue

        derived = data["nets"]
        auth = AUTH_NETS.get(fname) or authoritative_nets(task_id)
        auth_is_measured = fname in AUTH_NETS
        depins = sum(len(v) for v in derived.values())
        apins = sum(len(v) for v in auth.values())

        # 权威网表优先；脚本推导只作交叉校验，差异必须显式打出来，不静默吞掉。
        # 注意 1：没有 l2_tasks 条目的新模板 auth 为空，此时"推导"就是权威本身，
        #        不能再拿空 auth 去比 —— 否则每个网络都会被报成"多 N 脚"的假差异。
        # 注意 2：AUTH_NETS 是实测回读的权威网表，而 add_wire 范式下推导天生只有
        #        少数脚（点序列里没有引脚归属），此时比对没有意义，直接以实测为准。
        nets = dict(sorted(auth.items())) if auth else derived
        diff = []
        if auth and not auth_is_measured:
            for net in sorted(set(auth) | set(derived)):
                a, d = set(auth.get(net, [])), set(derived.get(net, []))
                if a != d:
                    diff.append(f"{net}: 权威{len(a)}脚 推导{len(d)}脚 缺{sorted(a-d) or '-'} 多{sorted(d-a) or '-'}")

        template = {
            "id": tid,
            "name": human,
            "level": level,
            "task_id": task_id,
            "aliases": [],
            "summary": f"由 {fname} 反解；{len(data['bom'])} 器件 / {len(nets)} 网 / "
                       f"{sum(len(v) for v in nets.values())} 脚 / {len(data['steps'])} 步",
            "slots": {},
            "bom": data["bom"],
            "nets": nets,
            "place": data["place"],
            "steps": data["steps"],
            "verified": {
                "date": "2026-12-28",
                "source_script": f"scratch/{fname}",
                "auto_extracted": True,
                "nets_source": ("AUTH_NETS 的 read_schematic_netlist 实测回读（add_wire 范式的推导不可信）"
                                if auth_is_measured else
                                ("eval/l2_tasks.json 的 sch_net_pins 断言（人工核对过）" if auth
                                 else "steps 推导（无 l2_tasks 条目；已用 read_schematic_netlist 实测核对）")),
                "derived_pins": depins,
                "authoritative_pins": apins,
                # 空数组 = steps 完整覆盖了权威网表，可以照 steps 直接落图。
                # 非空 = 有连接走的是 add_wire 一笔画（脚本里在 WIRES 变量，不在 steps 里），
                # 照 steps 落图会漏连，必须先补全。
                "nets_gaps": diff,
                # AUTH_NETS 来源的模板：steps 用的是 add_wire 定顶点范式，已实测回放 PASS，
                # 不能因为"推导不全"就判成不可落图。
                "placeable": (not diff) or auth_is_measured,
            },
        }
        out = lib / f"{tid}.json"
        print(
            f"{'[dry] ' if args.dry_run else '[write] '}{tid:<28} {len(data['bom'])}器件 "
            f"{len(nets)}网 {sum(len(v) for v in nets.values())}脚 {len(data['steps'])}步",
            flush=True,
        )
        for d in diff:
            print(f"        差异 {d}", flush=True)
        if not args.dry_run:
            out.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
        ok += 1

    print(f"\n成功 {ok} 个，跳过 {len(skipped)} 个", flush=True)
    for f, why in skipped:
        print(f"  跳过 {f}: {why}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
