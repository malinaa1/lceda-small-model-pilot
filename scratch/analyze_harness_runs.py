"""harness v3 三层分解统计：截断率 / 解析率 / netlist 字段存在率 / rubric 通过率。

用法：
  python scratch/analyze_harness_runs.py [--runs-dir eval/harness_pack_v3/runs_maxnew_fix1] [--tags base,mix_v2,mix_v3,mix_v4]
  [--out reports/harness_3level_<suffix>.json]

说明：
  - truncated：优先用新脚本写入的 `_truncated` 标记；旧 runs 没有该字段时按「解析失败且输出≥maxNew」推断（未知记 None）。
  - netlist_present：解析成功且 netlist 是非空 dict。
  - rubric_ok：用 eval_harness_v3_stage2 的 parse_nets/ref_groups/try_align 判分（与 report_layered_grading 同参）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
for p in (str(ROOT), str(ROOT / "scratch"), str(ROOT / "eval")):
    if p not in sys.path:
        sys.path.insert(0, p)

from grade_harness_semantic import parse_nets, ref_groups  # noqa: E402
from grade_harness_v2 import try_align  # noqa: E402

TASKS_JSON = ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json"


def analyze_tag(runs_dir: Path, tag: str, tasks: list[dict]) -> dict:
    rows = []
    for t in tasks:
        p = runs_dir / tag / f"{t['id']}.json"
        if not p.exists():
            rows.append({"id": t["id"], "missing": True})
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        parsed = not bool(d.get("_parseFailed"))
        trunc = d.get("_truncated")
        max_new = d.get("_maxNew")
        nl = d.get("netlist")
        has_nl = bool(parsed and isinstance(nl, dict) and nl)
        gen = str(t.get("expect_behavior") or "generate") == "generate"
        rubric = None
        why = ""
        if gen and parsed:
            pred = parse_nets(nl) if isinstance(nl, dict) else {}
            ok, why = try_align(pred, ref_groups(t.get("assertions") or {}))
            rubric = bool(ok)
        rows.append({"id": t["id"], "level": t.get("level"), "expect": t.get("expect_behavior"),
                     "parsed": parsed, "truncated": trunc, "maxNew": max_new,
                     "netlist_present": has_nl, "rubric_ok": rubric, "rubric_why": why})
    done = [r for r in rows if not r.get("missing")]
    gen_done = [r for r in done if (r.get("expect") or "generate") == "generate"]
    parsed_n = sum(1 for r in done if r.get("parsed"))
    trunc_n = sum(1 for r in done if r.get("truncated") is True)
    trunc_unknown = sum(1 for r in done if r.get("truncated") is None)
    has_nl = sum(1 for r in gen_done if r.get("netlist_present"))
    rubric_n = sum(1 for r in gen_done if r.get("rubric_ok"))
    return {
        "tag": tag, "n": len(rows), "done": len(done),
        "truncated": trunc_n, "truncatedUnknown": trunc_unknown,
        "parsed": parsed_n, "parseRate": round(parsed_n / max(1, len(done)), 4),
        "netlistPresent": has_nl, "genN": len(gen_done),
        "rubricOk": rubric_n, "rubricRate": round(rubric_n / max(1, len(gen_done)), 4),
        "rows": rows,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs-dir", default=str(ROOT / "eval/harness_pack_v3/runs_maxnew_fix1"))
    ap.add_argument("--tags", default="base,mix_v2,mix_v3,mix_v4")
    ap.add_argument("--out", default="")
    args = ap.parse_args(argv)
    tasks = json.loads(TASKS_JSON.read_text(encoding="utf-8"))["tasks"]
    tags = [t.strip() for t in args.tags.split(",") if t.strip()]
    out = {}
    print(f"{'tag':10s} {'done':>5s} {'trunc':>6s} {'parse':>7s} {'parse%':>7s} {'netlist':>8s} {'rubric':>7s}")
    for tag in tags:
        r = analyze_tag(Path(args.runs_dir), tag, tasks)
        out[tag] = r
        print(f"{tag:10s} {r['done']:5d} {r['truncated']:6d} {r['parsed']:7d} {r['parseRate']*100:6.1f}% "
              f"{r['netlistPresent']:8d} {r['rubricOk']:7d}")
    if args.out:
        Path(args.out).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print("->", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
