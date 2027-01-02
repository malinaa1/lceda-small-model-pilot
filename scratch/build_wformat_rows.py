"""W 格式单轮样本（契约对齐）：模板 → 「需求 + 器件清单表 + 提交格式」 → 单个 JSON。

背景（2027-01-02 mix_v4 复盘）：
  DRAW 轨迹教的是多轮 {"actions":[...]} + FINAL: {"netlist_ok":...}，而 harness v3 的 W 题要的是
  单个 JSON {"id","behavior","actions","netlist":{"网络名":["R1.1",...]}}。DRAW 数据里没有任何一条
  assistant 消息输出过 netlist 映射 → mix_v4 训完后 W 题里 netlist 字段缺失/结构错乱/输出被截断。
  本脚本把 19 个已验证模板（× 网络重命名变体 × 措辞风格）离线改写成 W 题同构的单轮样本，
  系统提示词与 harness v3 评测完全一致；答案 actions 为空数组（stage2 只用 netlist 做确定性绘制）。

网表真值：模板 nets（vi>0 按 DRAW 同规则重命名）。2027-01-02 已核对：57/57 变体的模板 nets 与
DRAW 真机末段回读（read_schematic_netlist）逐脚完全一致。

用法：
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\build_wformat_rows.py [--max-var 3] [--styles 0,1,2]
输出：
  data/wformat_traj.jsonl
  reports/wformat_build_report.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
for p in (str(ROOT), str(ROOT / "scratch")):
    if p not in sys.path:
        sys.path.insert(0, p)

from build_draw_traj import LIB, build_variants, list_placeable_templates  # noqa: E402
from actions import component_kb  # noqa: E402

# 与 scratch/eval_harness_v3_4b.py 的 SYS 逐字一致（评测时用的就是这句）
SYS_W = ("你是嘉立创EDA专业版电路设计助手。只依据题面给的需求与器件清单作答，"
         "按题面要求只输出一个 JSON 对象，不要输出其它文字。")

REQ_STYLES = (
    "{name}：{summary}",
    "{summary}",
    "请设计「{name}」：{summary}",
)

# style 3 = 口语化「一句话需求」（模仿 harness v3 W 题面的「需求（用户原话）」风格，比模板 summary 简短）
# 2027-01-02 mix_v6：W 题的需求都是这种短句（如「5V 输入转 3.3V，输入输出各放一个 10uF 电容，加个电源指示灯。」），
# v5 的 WFMT 只有长 summary 风格，分布有偏差；这里给 19 模板各写一句准确对应模板网表的短需求。
TERSE_STYLE = 3
TERSE_REQ = {
    "breath555_typec_liion": "Type-C 5V 输入给 TP4056 充 18650 电池，电池经开关给 555 定时器供电，555 输出点亮 LED 做定时闪灯。",
    "cascade_ldo_5v_33_25": "5V 输入经两级 LDO 串联稳压：第一级出 3.3V，第二级再稳压出一路低压输出，输出经 1k 电阻点亮 LED 指示。",
    "dcdc_buck_mt2492_3v3": "12V 输入用 MT2492 降压到 3.3V：输入放 22uF 电容，BS-SW 加 22nF 自举电容，SW 经 4.7uH 电感输出，FB 用 45.3k/10k 分压，EN 经 100k 上拉到输入自启动。",
    "diode_or_gate": "两路输入各经一颗 1N4148W 汇到 OR_OUT 做二极管或门，输出经下拉电阻和 100nF 滤波，再经一颗电阻点亮 LED 指示。",
    "dual_channel_adc_front": "5V 输入分两路，各用 20k 上臂电阻分压到约 1.67V，下臂电阻到地，每路并 100nF 电容做 RC 滤波，输出两路 ADC 采样。",
    "dual_led_555_pot": "5V 供电，NE555 接成无稳态：定时电容加 100k 电位器调频率，DISCH 接电阻；输出经 1k 点亮一颗 LED，另有一路经 1k 常亮 LED。",
    "i2c_level_shifter_2n7002": "用两颗 2N7002 做 I2C 双向电平转换：栅极接 3.3V 侧电源，源极接 3.3V 侧 SDA/SCL，漏极接 5V 侧 SDA/SCL；四颗 10k 上拉分别拉到两侧电源，两侧电源各加 100nF 去耦。",
    "ldo_with_enable_softstart": "5V 转 3.3V 用带使能脚的 RT9013：输入输出各加 1uF 电容，EN 经上拉电阻接到输入、并 100nF 软启动电容到地，输出经 1k 点亮 LED 指示。",
    "liion_charger_3v3_guard": "Type-C 5V 输入给 TP4056 充 18650 电池，电池经开关后给 3.3V LDO 供电；TL431 和 LM393 做低压保护，充电灯、电源灯、告警灯三颗 LED 做指示。",
    "lm393_low_batt_alarm": "用 LM393 做电池欠压告警：VBAT_IN 经两颗 20k 分压接 IN1+，5V 经两颗 20k 分压得 2.5V 参考接 IN1-；OUT1 经 10k 上拉到 5V，低电平时经 1k 点亮 LED；未用通道 IN2+ 接参考、IN2- 接地；VCC 加 100nF 去耦。",
    "npn_lowside_driver_5v": "S8050 NPN 做低边负载驱动：控制信号 DRV_IN 经 1k 接基极、基极 10k 下拉到地，集电极接 LOAD_SW，发射极接地；1N4148W 续流二极管阳极接 LOAD_SW、阴极接 5V。",
    "opamp_lm358_noninv_gain2": "LM358 单电源 5V 做同相放大 2 倍：SIG_IN 经 1k 接 IN1+，Rf=10k 从 OUT1 反馈到 IN1-，Rg=10k 从 IN1- 接地，输出 AMP_OUT；VCC 加 100nF 去耦；未用通道接成跟随器（OUT2 与 IN2- 同网，IN2+ 接地）。",
    "pmos_reverse_protection": "5~9V 输入经 AO3401A PMOS 做防反接：VIN_RAW 接漏极，源极输出 VIN_PROT；栅极经 20k 下拉到地；输出并 100nF 电容，再经 1k 点亮 LED 指示。",
    "resistor_divider_rc": "12V 输入经 R1 68k 与 R2 分压得到采样点，并 100nF 电容做 RC 滤波到地。",
    "single_ldo_with_indicator": "5V 输入用 AMS1117 转 3.3V：输入放一颗 10uF、输出放三颗 10uF 去耦，3.3V 经 1k 电阻点亮一颗红色 LED 做电源指示。",
    "tl431_vref_2v5": "用 TL431 做 2.5V 基准：5V 输入经 1k 限流接阴极，阴极与 REF 短接输出 VREF25，阳极接地；20k 负载电阻从输出到地，输入侧 100nF 去耦。",
    "two_stage_rc_lowpass": "5V 输入做两级 RC 低通滤波：三颗电阻串联，电容分别接中间节点和输出节点到地，输出经 LED 指示。",
    "typec_16p_cc_5v_sink": "Type-C 16P 母座做 5V 受电：CC1、CC2 各接一颗 5.1k 下拉电阻到地，VBUS 合并引出并放 10uF 和 100nF 去耦，GND 合并，DP/DM 并接引出 USB_DP/USB_DM。",
    "usb_uart_ch340c_5v": "CH340C 做 USB 转 TTL 串口，5V 供电：VCC 放 100nF 和 10uF 去耦，V3 接 100nF 到地，UD+/UD- 直连 USB_DP/USB_DM，引出 TXD/RXD/CTS/DTR/RTS，5V 经 1k 点亮电源 LED。",
}

ANSWER_SUFFIX = """- `netlist` 的键是**你自己命名的网络名**（电气连通即可，名字不参与判分）"""

PASSIVE_NAMES = {"端子1", "端子2", "1", "2", "A", "B"}


def pin_defs_for(lcsc: str) -> str:
    """从组件 KB 卡生成「引脚定义」列文本（与 W 题面同风格）。"""
    card = component_kb.load_card(str(lcsc))
    pins = (card or {}).get("pins") or {}
    if not pins:
        raise ValueError(f"KB 无引脚信息: {lcsc}")
    names = [str((v or {}).get("name") or "") for _, v in sorted(pins.items(), key=lambda kv: str(kv[0]))]
    keys = sorted(pins.keys(), key=str)
    if len(keys) == 2 and all((n in PASSIVE_NAMES or not n) for n in names):
        return "1、2（无极性）"
    return ", ".join(f"{k}={str((pins[k] or {}).get('name') or '').strip()}" for k in keys)


def bom_table_rows(tpl: dict) -> list[str]:
    rows = []
    for b in tpl.get("bom") or []:
        des = str(b.get("designator") or "")
        lcsc = str(b.get("lcsc") or "")
        val = str(b.get("value") or "")
        fp = str(b.get("footprint") or "")
        rows.append(f"| {des} | {lcsc} | {val} | {pin_defs_for(lcsc)} | {fp} |")
    return rows


def render_task_md(wid: str, requirement: str, table_rows: list[str]) -> str:
    # 2027-01-02 mix_v6：样板文字压缩版（说明句 + 提交格式样例精简，省 ~40 tokens，
    # 让 14 器件的 breath555 模板能塞进 1280 预算；表头/段落结构与 W 题面保持同构）
    return (
        f"# {wid}（题面）\n\n"
        f"## 需求（用户原话）\n\n{requirement}\n\n"
        "## 可用器件清单（必须用这套位号、LCSC 编号、引脚号）\n\n"
        "| 位号 | LCSC | 型号/值 | 引脚定义 | 封装 |\n|---|---|---|---|---|\n"
        + "\n".join(table_rows) + "\n\n"
        "说明：引脚定义是功能名不是网络名，连接关系自己推；位号、引脚号照表用，n/c 脚可悬空。\n\n"
        "## 提交格式\n\n"
        "```json\n"
        f'{{"id": "{wid}", "behavior": "generate", "actions": [], "netlist": {{"网络名": ["R1.1", "C1.2"]}}}}\n'
        "```\n\n" + ANSWER_SUFFIX
    )


def build_row(variant: dict, style: int) -> dict:
    """variant 来自 build_variants 的元素：{tid, vid, t2, renamed, style}。style 显式传入（与变体解耦）。"""
    tid = str(variant["tid"])
    vid = str(variant["vid"])          # 如 single_ldo_with_indicator#v0
    vi = int(vid.rsplit("#v", 1)[1])
    t2 = variant["t2"]
    name = str(t2.get("name") or tid)
    summary = str(t2.get("summary") or "").strip()
    wid = f"WF_{tid}_v{vi}_s{int(style)}"
    if int(style) == TERSE_STYLE:
        if tid not in TERSE_REQ:
            raise KeyError(f"terse requirement missing for template {tid}")
        requirement = TERSE_REQ[tid]
    else:
        requirement = REQ_STYLES[int(style) % len(REQ_STYLES)].format(name=name, summary=summary)
    prompt_md = render_task_md(wid, requirement, bom_table_rows(t2))
    nets = t2.get("nets") or {}
    if not nets:
        raise ValueError(f"模板无 nets: {tid}")
    answer = {"id": wid, "behavior": "generate", "actions": [],
              "netlist": {str(k): [str(p) for p in v] for k, v in nets.items()}}
    return {
        "task_type": "WFMT",
        "id": wid,
        "split": "train",
        "messages": [
            {"role": "system", "content": SYS_W},
            {"role": "user", "content": prompt_md},
            {"role": "assistant", "content": json.dumps(answer, ensure_ascii=False, separators=(",", ":"))},
        ],
        "loss_mask": "assistant_only",
        "meta": {
            "template": tid, "variant": vid, "vi": vi, "style": int(style),
            "renamed_nets": variant.get("renamed") or {},
            "n_nets": len(nets), "n_pins": sum(len(v) for v in nets.values()),
            "source": "template_nets_eda_readback_verified",
        },
    }


def validate_row(row: dict, expected_nets: dict | None = None) -> tuple[bool, str]:
    msgs = row.get("messages") or []
    if len(msgs) != 3 or msgs[0].get("role") != "system" or msgs[0].get("content") != SYS_W:
        return False, "system_prompt_mismatch"
    if msgs[1].get("role") != "user" or "## 提交格式" not in str(msgs[1].get("content")):
        return False, "user_prompt_shape"
    if msgs[2].get("role") != "assistant":
        return False, "assistant_missing"
    try:
        ans = json.loads(msgs[2]["content"])
    except Exception:
        return False, "answer_not_json"
    if ans.get("behavior") != "generate" or not isinstance(ans.get("actions"), list):
        return False, "answer_fields"
    nl = ans.get("netlist")
    if not isinstance(nl, dict) or not nl:
        return False, "answer_netlist_empty"
    if expected_nets is not None and nl != expected_nets:
        return False, "answer_netlist_mismatch"
    for pins in nl.values():
        if not pins or any("." not in str(p) for p in pins):
            return False, "bad_pin_ref"
    return True, "ok"


def build_all(max_var: int = 3, styles: tuple[int, ...] = (0, 1, 2)) -> list[dict]:
    tids = sorted(list_placeable_templates(LIB))
    templates = [json.loads((LIB / f"{tid}.json").read_text(encoding="utf-8")) for tid in tids]
    variants = build_variants(templates, list(styles), max(1, max_var))
    rows = []
    for v in variants:
        expected = {str(k): [str(p) for p in pins] for k, pins in (v["t2"].get("nets") or {}).items()}
        for s in styles:
            row = build_row(v, s)
            ok, why = validate_row(row, expected)
            if not ok:
                raise AssertionError(f"{row['id']} invalid: {why}")
            rows.append(row)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-var", type=int, default=6)
    ap.add_argument("--styles", default="0,1,2,3")
    ap.add_argument("--out", default=str(ROOT / "data/wformat_traj.jsonl"))
    ap.add_argument("--report", default=str(ROOT / "reports/wformat_build_report.json"))
    ap.add_argument("--max-len", type=int, default=1280)
    args = ap.parse_args(argv)

    styles = tuple(int(x) for x in args.styles.split(",") if x.strip())
    rows = build_all(max_var=args.max_var, styles=styles)

    # token 预算预检（真实 tokenizer）：超 1280 的行不进正训练集（encode_sample 会跳过），落报告留档
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(r"D:\MOD\text\artifacts\base_model_v4", trust_remote_code=True)
    kept, skipped = [], []
    for r in rows:
        n = len(tok.apply_chat_template(r["messages"], tokenize=True, add_generation_prompt=False))
        r["meta"]["tokens"] = n
        if n > args.max_len:
            skipped.append({"id": r["id"], "tokens": n})
        else:
            kept.append(r)
    if not kept:
        raise AssertionError("WFMT 样本全部超预算")
    rows = kept
    lens = [r["meta"]["tokens"] for r in rows]

    out_p = Path(args.out)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
    from collections import Counter
    rep = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "count": len(rows),
        "skippedOverBudget": skipped,
        "templates": dict(Counter(r["meta"]["template"] for r in rows)),
        "styles": dict(Counter(r["meta"]["style"] for r in rows)),
        "tokens": {"min": min(lens), "max": max(lens), "mean": round(sum(lens) / len(lens), 1)},
        "max_len": args.max_len,
        "out": str(out_p),
    }
    Path(args.report).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in rep.items() if k != "templates"}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
