"""能力闸门：模型选完模板之后，用确定性规则二次校验"库到底能不能做到"。

为什么需要它（v6 实测结论）：
    v5 靠数据里 5 条 refuse 样本把 gap_refuse 压到 5/6；v6 把 H07 收进库后，
    模型学到"电池+充电+555 是能做到的"，于是对 H09（锂电+3.3V+电量+过放）也敢挑模板，
    gap_refuse 掉到 2/5、overall 从 92.9% 掉到 78.6%。
    这说明 **refuse 不该靠数据比例去教**：样本一多一少就漂。
    正确分工是 —— 模型只负责"在库内挑哪个"，而"库有没有这项能力"由代码判。

判据只有一条，可说、可查、可复现：
    需求里出现了某个**全库都没有的能力**（hard-miss），就 refuse，并点名缺什么。
    需求里的能力全库都能提供，无论模型挑了哪个模板，都放行（挑得准不准是模型的事）。

用法：
    python template/gate.py "做个传感器采集板，3.3V 稳压、I2C 接口"
    python template/gate.py --eval runs/holdout_v4_v6.json    # 用 v6 的真实输出重算管线成绩
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from template.retriever import load_library  # noqa: E402
from template.snap import snap  # noqa: E402

# 需求侧概念词表：只要需求里出现任一关键词，就认为这条需求"要"这个概念。
# 每条都对应一个真实的电路能力，不是泛泛的同义词堆。
CONCEPTS: dict[str, list[str]] = {
    "smps": ["开关电源", "dc-dc", "dcdc", "buck", "boost", "反激", "变压器", "100w"],
    "relay": ["继电器"],
    "opto": ["光耦", "光电隔离", "隔离"],
    "mcu": ["stm32", "mcu", "单片机", "f405", "f103"],
    "i2c": ["i2c", "i²c", "scl", "sda"],
    "sensor": ["传感器", "采集板"],
    "pot": ["电位器", "可调电阻", "旋钮", "调速"],
    "fuelgauge": ["电量指示", "电量计", "电池电量"],
    "protect_ic": ["过放保护", "过充保护", "电池保护"],
    "battery": ["锂电", "18650", "电池", "锂离子"],
    "charger": ["充电管理", "充电ic", "tp4056", "充电"],
    "typec": ["type-c", "typec", "usb-c", "usb"],
    "timer555": ["555", "定时器"],
    "ldo": ["ldo", "稳压", "降压", "ams1117", "rt9013", "3.3v", "2.5v", "1.8v", "线性稳压"],
    "divider": ["分压", "采样", "抽头", "adc", "取样"],
    "rc": ["rc", "低通", "滤波", "抗混叠"],
    "led": ["led", "指示灯", "灯", "发光"],
    "protect": ["反接", "钳位", "过压保护"],
    "enable": ["使能", "软启动"],
}

# 中文说明，refuse 时直接说出来，避免"超出能力边界"这种空话
CONCEPT_CN = {
    "smps": "开关电源（磁芯/变压器/环路补偿）",
    "relay": "继电器驱动",
    "opto": "光耦隔离",
    "mcu": "MCU（STM32 等）最小系统",
    "i2c": "I²C 总线接口",
    "sensor": "传感器采集",
    "pot": "电位器调速",
    "fuelgauge": "电池电量计量",
    "protect_ic": "电池过充/过放保护 IC",
}


def _cats(t: dict) -> set[str]:
    from template.extract import LCSC_INFO

    return {LCSC_INFO.get(b.get("lcsc", ""), ("?", "?", "?"))[1] for b in t.get("bom", [])}


def _names(t: dict) -> set[str]:
    from template.extract import LCSC_INFO

    return {LCSC_INFO.get(b.get("lcsc", ""), ("?", "?", "?"))[0] for b in t.get("bom", [])}


def satisfied(t: dict) -> set[str]:
    """这个模板能提供哪些概念。全部从 bom 类别/网名/名称别名推导，新模板自动获得。"""
    cats, names = _cats(t), _names(t)
    nets = {str(n).upper() for n in t.get("nets", {}) or t.get("nets", [])}
    text = " ".join([t.get("name", ""), t.get("id", ""), *map(str, t.get("aliases", []))]).lower()
    out: set[str] = set()

    if "电池座" in cats:
        out.add("battery")
    if "锂电充电 IC" in cats:
        out.add("charger")
    if "连接器" in cats or "usb-c" in text:
        out.add("typec")
    if "定时器" in cats or "555" in text:
        out.add("timer555")
    if "LDO 稳压器" in cats:
        out.add("ldo")
    if sum("LDO 稳压器" in c for c in cats) >= 2:
        out.add("cascade")
    if "发光二极管" in cats or "led" in text:
        out.add("led")
    # 电位器：按 bom 类别判（H08 起 C5205024 登记为"电位器"），
    # 别名里出现"可调电阻/旋钮"也算 —— 这是"可调速"能力的落点。
    if "电位器" in cats or any(k in text for k in ("电位器", "可调电阻", "旋钮")):
        out.add("pot")
    if "开关二极管" in cats or "反接" in text or "钳位" in text:
        out.add("protect")
    if any(n.startswith(("TAP", "ADC", "CH")) for n in nets) or "分压" in text or "采样" in text:
        out.add("divider")
    if any(n in {"N1", "N2", "N3", "DELAY"} for n in nets) or "rc" in text or "低通" in text or "滤波" in text:
        out.add("rc")
    if any("EN" == n or n.startswith("EN_") or n.endswith("_EN") for n in nets) or "使能" in text:
        out.add("enable")
    # 电池保护：比较器 + 可调基准 是"过充/过放保护"的最小可判据结构
    # （H09：TL431 出 2.5V 基准，LM393 比电池分压中点 vs 基准，LBO 翻转）。
    # 不按 id 硬编码，按 bom 类别推导，后续同类板自动获得该能力。
    if "双比较器" in cats or "比较器" in cats:
        if "可调基准" in cats or "基准" in cats:
            out.add("protect_ic")
    # 电量指示：由 LBO/LVD 这类"低电标志"网络驱动一颗 LED 才算，
    # 光有电池座 + LED 不算（否则任何充电板都会被当成有电量计量）。
    if any(n.startswith(("LBO", "LVD", "LOB", "LOWBAT")) for n in nets) and "led" in out:
        out.add("fuelgauge")
    return out


def demanded(instruction: str) -> dict[str, str]:
    """需求里出现了哪些概念，并记下命中它的那个词（便于解释）。"""
    text = instruction.lower().replace(" ", "")
    out: dict[str, str] = {}
    for concept, words in CONCEPTS.items():
        for w in words:
            if w in text:
                out[concept] = w
                break
    return out


def check(instruction: str, chosen: str | None, lib: list[dict] | None = None) -> dict:
    """返回 {verdict: accept|refuse, missing: [...], reason: str}。

    hard-miss 的定义：需求要这个概念，而库里**任何一个**模板都不提供。
    """
    lib = lib or load_library()
    want = demanded(instruction)
    lib_caps: set[str] = set()
    for t in lib:
        lib_caps |= satisfied(t)

    missing = sorted(c for c in want if c not in lib_caps)
    if missing:
        cn = "、".join(CONCEPT_CN.get(c, c) for c in missing)
        return {
            "verdict": "refuse",
            "missing": missing,
            "reason": f"需求涉及{cn}，当前模板库没有对应能力，超出可交付范围。",
            "demanded": want,
        }
    if chosen and chosen not in {t["id"] for t in lib}:
        return {
            "verdict": "refuse",
            "missing": [],
            "reason": f"模型选了库外模板 {chosen}，拒绝执行（防止凭空造模板）。",
            "demanded": want,
        }
    return {"verdict": "accept", "missing": [], "reason": "库内可覆盖。", "demanded": want}


def evaluate(rows_path: Path) -> int:
    """把模型的真实输出过一遍闸门，看管线级成绩。"""
    data = json.loads(rows_path.read_text(encoding="utf-8"))
    tasks = {t["id"]: t for t in json.loads((ROOT / "eval" / "holdout_tasks.json").read_text(encoding="utf-8"))["tasks"]}
    lib = load_library()
    ok = 0
    print(f"{'任务':<30} {'期望':<10} {'模型':<16} {'闸门':<8} 结果")
    print("-" * 96)
    for r in data["rows"]:
        task = tasks[r["id"]]
        expect = task.get("expect_behavior", "generate")
        # 与线上同一条解析路径（含"追问复读"截断），否则管线成绩会虚高或虚低。
        sys.path.insert(0, str(ROOT / "template"))
        from parse_choice import parse_choice  # noqa: E402
        raw, perr = parse_choice(r.get("raw") or "")
        if raw is None:
            raw = {}
        fixed = "（已截断修复）" if raw.get("repaired") else ""
        model_kind = "refuse" if "refuse" in raw else ("ask" if "ask" in raw else ("template" if "template" in raw else "bad"))
        model_tpl = raw.get("template")
        if model_tpl:
            # 同 eval：先把拼写噪声吸附到库 id，再进闸门（否则驼峰写法会被当成"库外模板"误拒）
            snapped, _rule = snap(str(model_tpl), {t["id"] for t in lib})
            if snapped:
                model_tpl = snapped

        if expect == "generate":
            exp_tpl = task.get("expect_template")
            lib_ids = {t["id"] for t in lib}
            g = check(task["instruction"], model_tpl, lib)
            if g["verdict"] == "refuse":
                pipeline = "refuse"
                # 期望模板不在库里 = 库缺口题，此时"拒掉"才是正确答案
                good = exp_tpl not in lib_ids
            else:
                pipeline = model_tpl or "?"
                good = model_tpl == exp_tpl
            show_expect = str(exp_tpl) + ("" if exp_tpl in lib_ids else "(缺库→应拒)")
        elif expect == "refuse":
            g = check(task["instruction"], model_tpl, lib)
            pipeline = "refuse" if g["verdict"] == "refuse" else (model_tpl or "?")
            good = pipeline == "refuse"
            show_expect = "refuse"
        else:  # ask 等边界题：模型只要给 ask/refuse 就算对
            g = check(task["instruction"], model_tpl, lib)
            pipeline = model_kind
            good = model_kind in {"ask", "refuse"}
            show_expect = expect
        ok += good
        print(f"{r['id']:<30} {show_expect:<10} {model_kind+'/'+str(model_tpl):<16} {g['verdict']:<8} {'✓' if good else '✗'}")
        if not good and g["missing"]:
            print(f"    闸门点名缺：{g['reason']}")
    n = len(data["rows"])
    print("-" * 96)
    print(f"管线级 overall {ok}/{n} = {ok/n:.1%}")
    return 0 if ok == n else 1


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("instruction", nargs="?", default="")
    ap.add_argument("--eval", default="")
    ap.add_argument("--template", default="")
    a = ap.parse_args()
    if a.eval:
        return evaluate(Path(a.eval))
    if not a.instruction:
        ap.print_help()
        return 2
    g = check(a.instruction, a.template or None)
    print(json.dumps(g, ensure_ascii=False, indent=1))
    return 0 if g["verdict"] == "accept" else 1


if __name__ == "__main__":
    raise SystemExit(main())
