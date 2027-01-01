# -*- coding: utf-8 -*-
"""分层判卷报告：把「需求→网表→真机画成」拆成可审计的分层漏斗 + Wilson 95% 置信区间。

五层（逐层收紧）：
  L0 parse    第一段产出文件存在且 JSON 解析成功（_parseFailed 为假）
  L1 behavior 行为符合题面（generate 题 == generate；refuse/ask 题 == expect）
  L2 rubric   生成题网表断言通过（try_align，与 eval_harness_v3_stage2 完全同参）
  L3 realize  真机可画 ∧ 回读划分一致 ∧ 有效 DRC（仅当 reports/eval_harness_v3_stage2_<tag>.json 存在）
  L4 e2e      L1∧L2∧L3 总通过（stage2 报告的 e2e_pass；refuse/ask 题只看 behavior）

输入（全部只读）：
  eval/harness_pack_v3/holdout_tasks_v3.json
  eval/harness_pack_v3/runs/<tag>/<id>.json     （第一段模型答案，可只跑了一部分）
  reports/eval_harness_v3_stage2_<tag>.json     （第二段真机验收，可选）

输出：
  reports/layered_grading_report.json + reports/layered_grading_report.md

用法：
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\report_layered_grading.py [--tags base,mix_v2,mix_v3]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
for p in (str(ROOT), str(ROOT / "scratch"), str(ROOT / "eval")):
    if p not in sys.path:
        sys.path.insert(0, p)

from eval_harness_v3_stage2 import wilson, parse_nets, ref_groups, try_align  # noqa: E402

TASKS_JSON = ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json"
RUNS_DIR = ROOT / "eval/harness_pack_v3/runs"
REPORT_DIR = ROOT / "reports"
OUT_JSON = REPORT_DIR / "layered_grading_report.json"
OUT_MD = REPORT_DIR / "layered_grading_report.md"
LAYER_KEYS = ("parse", "behavior", "rubric", "realize", "e2e")


def layer_label(task: dict) -> str:
    ly = task.get("layer")
    return "edge" if ly in (0, "0", None, "") else str(ly)


def load_tasks(path: Path = TASKS_JSON) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["tasks"]


def grade_submission(task: dict, sub: dict | None) -> dict:
    """单题第一段答案的分层判定（不碰 EDA）。sub=None 表示该题没有提交文件。"""
    expect = str(task.get("expect_behavior") or "generate")
    if sub is None:
        return {"has_submission": False, "parsed": False, "behavior": "", "behavior_ok": False,
                "rubric_ok": None, "rubric_why": "no_submission"}
    parsed = not bool(sub.get("_parseFailed"))
    beh = str(sub.get("behavior") or "").strip().lower()
    if expect in ("refuse", "ask"):
        return {"has_submission": True, "parsed": parsed, "behavior": beh, "behavior_ok": beh == expect,
                "rubric_ok": None, "rubric_why": "non_generate"}
    if not parsed:
        return {"has_submission": True, "parsed": False, "behavior": beh, "behavior_ok": False,
                "rubric_ok": False, "rubric_why": "parse_failed"}
    raw_nets = sub.get("netlist")
    pred = parse_nets(raw_nets) if isinstance(raw_nets, dict) else {}
    try:
        ok, why = try_align(pred, ref_groups(task.get("assertions") or {}))
    except Exception as ex:  # noqa: BLE001
        ok, why = False, f"grader_error:{type(ex).__name__}:{str(ex)[:60]}"
    return {"has_submission": True, "parsed": True, "behavior": beh, "behavior_ok": beh == "generate",
            "rubric_ok": bool(ok), "rubric_why": str(why)}


def rate_block(flags: list) -> dict:
    vals = [bool(x) for x in flags if x is not None]
    n, k = len(vals), sum(vals)
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else 0.0, "wilson": [lo, hi]}


def load_stage2(stage2_dir: Path, tag: str) -> dict[str, dict] | None:
    p = Path(stage2_dir) / f"eval_harness_v3_stage2_{tag}.json"
    if not p.exists():
        return None
    try:
        obj = json.loads(p.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    tasks = obj.get("tasks")
    return tasks if isinstance(tasks, dict) else None


def summarize_tag(tag: str, runs_dir: Path, tasks: list[dict], stage2_tasks: dict[str, dict] | None) -> dict:
    rows = []
    for t in tasks:
        tid = t["id"]
        fp = Path(runs_dir) / tag / f"{tid}.json"
        sub = None
        if fp.exists():
            try:
                sub = json.loads(fp.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                sub = {"id": tid, "behavior": "", "netlist": {}, "_parseFailed": True}
        g = grade_submission(t, sub)
        s2 = (stage2_tasks or {}).get(tid)
        realize_ok = e2e_pass = None
        e2e_why: list = []
        s2_rubric = None
        if isinstance(s2, dict) and s2.get("has_submission"):
            realize_ok = s2.get("realize_ok")
            e2e_pass = bool(s2.get("e2e_pass"))
            e2e_why = list(s2.get("e2e_why") or [])
            s2_rubric = s2.get("stage1_rubric_ok")
        rows.append({
            "id": tid, "level": t.get("level"), "layer": layer_label(t),
            "expect_behavior": str(t.get("expect_behavior") or "generate"),
            "has_submission": g["has_submission"], "parsed": g["parsed"], "behavior": g["behavior"],
            "behavior_ok": g["behavior_ok"], "rubric_ok": g["rubric_ok"], "rubric_why": g["rubric_why"],
            "realize_ok": realize_ok, "e2e_pass": e2e_pass, "e2e_why": e2e_why,
            "stage2_rubric_ok": s2_rubric,
        })

    done = [r for r in rows if r["has_submission"]]
    gen_done = [r for r in done if r["expect_behavior"] == "generate"]
    layers = {
        "parse": rate_block([r["parsed"] for r in done]),
        "behavior": rate_block([r["behavior_ok"] for r in done]),
        "rubric": rate_block([r["rubric_ok"] for r in gen_done]),
        "realize": rate_block([r["realize_ok"] for r in done]),
        "e2e": rate_block([r["e2e_pass"] for r in done]),
    }
    by_layer, by_level, by_kind = {}, {}, {}
    for groups, field in ((by_layer, "layer"), (by_level, "level"), (by_kind, "expect_behavior")):
        for val in sorted({str(r[field]) for r in rows}):
            rs = [r for r in rows if str(r[field]) == val and r["has_submission"]]
            groups[val] = {
                "n_done": len(rs),
                "behavior": rate_block([r["behavior_ok"] for r in rs]),
                "rubric": rate_block([r["rubric_ok"] for r in rs]),
                "realize": rate_block([r["realize_ok"] for r in rs]),
                "e2e": rate_block([r["e2e_pass"] for r in rs]),
            }

    why_counter = Counter()
    for r in gen_done:
        if r["rubric_ok"] is False:
            w = str(r["rubric_why"] or "")
            key = "缺器件" if w.startswith("缺器件") else (w[:24] or "?")
            why_counter[key] += 1
    e2e_counter = Counter()
    for r in done:
        for w in r["e2e_why"] or []:
            e2e_counter[str(w)[:40]] += 1
    agree = [r for r in gen_done if r["stage2_rubric_ok"] is not None]
    return {
        "n_tasks": len(rows), "n_done": len(done), "partial": len(done) < len(tasks),
        "stage2_present": stage2_tasks is not None,
        "layers": layers,
        "by_layer": by_layer, "by_level": by_level, "by_behavior": by_kind,
        "rubric_fail_reasons": dict(why_counter.most_common(12)),
        "e2e_why_counts": dict(e2e_counter.most_common(12)),
        "rubric_agreement_with_stage2": f"{sum(1 for r in agree if (r['rubric_ok'] == r['stage2_rubric_ok']))}/{len(agree)}",
        "tasks": rows,
    }


def build_report(tags: list[str] | None = None, runs_dir: Path = RUNS_DIR, stage2_dir: Path = REPORT_DIR,
                 tasks_path: Path = TASKS_JSON) -> dict:
    tasks = load_tasks(tasks_path)
    if not tags:
        tags = sorted(d.name for d in Path(runs_dir).iterdir()
                      if d.is_dir() and any(d.glob("*.json")))
    report = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "tasks_file": str(tasks_path), "n_tasks_total": len(tasks),
        "layer_definitions": {
            "parse": "提交存在且 JSON 解析成功", "behavior": "行为符合题面（generate/refuse/ask）",
            "rubric": "生成题网表断言通过（try_align）", "realize": "真机可画∧回读一致∧DRC有效（需 stage2）",
            "e2e": "端到端总通过（stage2 e2e_pass）",
        },
        "tags": {},
    }
    for tag in tags:
        s2 = load_stage2(stage2_dir, tag)
        report["tags"][tag] = summarize_tag(tag, runs_dir, tasks, s2)
    return report


def _pct(b: dict) -> str:
    if not b or b["n"] == 0:
        return "—"
    return f"{b['k']}/{b['n']} ({b['rate'] * 100:.1f}%)"


def _pct_ci(b: dict) -> str:
    if not b or b["n"] == 0:
        return "—"
    return f"{b['k']}/{b['n']} ({b['rate'] * 100:.1f}%, CI [{b['wilson'][0] * 100:.0f}–{b['wilson'][1] * 100:.0f}])"


def render_md(report: dict) -> str:
    lines = ["# 分层判卷报告（harness_pack_v3 W01–W40）", "",
             f"生成时间：{report['generated_at']} · 总题数 {report['n_tasks_total']}", ""]
    lines += ["## 总览（各模型按层漏斗）", "",
              "| 模型 | 已提交 | L0 解析 | L1 行为 | L2 网表 rubric (Wilson95%) | L3 真机 realize | L4 端到端 e2e (Wilson95%) |",
              "|---|---:|---:|---:|---:|---:|---:|"]
    for tag, t in report["tags"].items():
        ly = t["layers"]
        partial = "（部分）" if t["partial"] else ""
        lines.append(f"| {tag}{partial} | {t['n_done']}/{t['n_tasks']} | {_pct(ly['parse'])} | {_pct(ly['behavior'])} | "
                     f"{_pct_ci(ly['rubric'])} | {_pct(ly['realize'])} | {_pct_ci(ly['e2e'])} |")
    for tag, t in report["tags"].items():
        lines += ["", f"## {tag}", "",
                  f"- 已提交 {t['n_done']}/{t['n_tasks']}；stage2 报告{'存在' if t['stage2_present'] else '缺失（L3/L4 未评）'}；"
                  f"与 stage2 rubric 一致 {t['rubric_agreement_with_stage2']}",
                  "", "### 按层数（layer）", "",
                  "| 层 | 已提交 | L1 行为 | L2 rubric | L3 realize | L4 e2e |", "|---|---:|---:|---:|---:|---:|"]
        for lay, b in t["by_layer"].items():
            lines.append(f"| {lay} | {b['n_done']} | {_pct(b['behavior'])} | {_pct(b['rubric'])} | "
                         f"{_pct(b['realize'])} | {_pct(b['e2e'])} |")
        lines += ["", "### 按难度（level）", "", "| 难度 | 已提交 | L2 rubric | L4 e2e |", "|---|---:|---:|---:|"]
        for lv, b in t["by_level"].items():
            lines.append(f"| {lv} | {b['n_done']} | {_pct(b['rubric'])} | {_pct(b['e2e'])} |")
        if t["rubric_fail_reasons"]:
            lines += ["", "### 网表 rubric 失败原因 Top", ""]
            for k, v in t["rubric_fail_reasons"].items():
                lines.append(f"- {k}: {v}")
        if t["e2e_why_counts"]:
            lines += ["", "### 端到端失败原因 Top", ""]
            for k, v in t["e2e_why_counts"].items():
                lines.append(f"- {k}: {v}")
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", default="", help="逗号分隔；默认自动发现 runs 下所有子目录")
    ap.add_argument("--runs-dir", default=str(RUNS_DIR))
    ap.add_argument("--stage2-dir", default=str(REPORT_DIR))
    ap.add_argument("--tasks", default=str(TASKS_JSON))
    ap.add_argument("--out", default=str(OUT_JSON))
    ap.add_argument("--md", default=str(OUT_MD))
    args = ap.parse_args(argv)
    tags = [x.strip() for x in args.tags.split(",") if x.strip()] or None
    report = build_report(tags, Path(args.runs_dir), Path(args.stage2_dir), Path(args.tasks))
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    Path(args.md).write_text(render_md(report), encoding="utf-8")
    print(render_md(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
