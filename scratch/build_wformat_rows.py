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
    return (
        f"# {wid}（题面）\n\n"
        f"## 需求（用户原话）\n\n{requirement}\n\n"
        "## 可用器件清单（必须用这套位号、LCSC 编号、引脚号）\n\n"
        "| 位号 | LCSC | 型号/值 | 引脚定义 | 封装 |\n|---|---|---|---|---|\n"
        + "\n".join(table_rows) + "\n\n"
        "说明：上表「引脚定义」是引脚的功能名，不是网络名；连接关系要你自己推。"
        "位号、引脚号必须照表使用，标了 n/c 的脚可悬空。\n\n"
        "## 提交格式\n\n"
        "```json\n"
        f'{{"id": "{wid}", "behavior": "generate" | "refuse" | "ask", '
        '"actions": [{"tool": "...", "args": {}}], "netlist": {"网络名": ["R1.1", "C1.2"]}}\n'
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
    ap.add_argument("--max-var", type=int, default=3)
    ap.add_argument("--styles", default="0,1,2")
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
