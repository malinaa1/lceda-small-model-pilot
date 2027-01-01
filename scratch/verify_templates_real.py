"""真机校验模板步骤：按 binder 展开的 places+steps 重放，验网表一致 + DRC 有效通过。

用法: python scratch/verify_templates_real.py <tid> [<tid> ...] [--sid SID]
每个模板：清板 → 放件 → 逐步执行（遇挫即停）→ 回读网表比对 → run_sch_drc → drc_summary。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import build_traj_v2 as v2mod  # noqa: E402
import build_draw_traj as bdt  # noqa: E402
from actions import executor  # noqa: E402
from eval_harness_v3_stage2 import drc_summary  # noqa: E402
from template import binder  # noqa: E402

DEFAULT_SID = "687c8d19-2cb3-4928-b63e-1cf61959ca6c"


def verify_one(tid: str, sid: str) -> dict:
    t = json.loads((bdt.LIB / f"{tid}.json").read_text(encoding="utf-8"))
    plan = binder.bind(tid, template=t)
    out = {"tid": tid, "n_actions": len(plan["places"]) + len(plan["steps"]), "steps_ok": True, "failed_step": None}
    if not v2mod.clean_board(sid):
        out.update(steps_ok=False, failed_step="clean_board")
        return out
    actions = list(plan["places"]) + list(plan["steps"])
    for i, a in enumerate(actions):
        r = executor.execute_action(a["action"], a.get("arguments", {}), sid)
        if not r.get("ok"):
            out.update(steps_ok=False, failed_step=f"{i}:{a['action']}:{json.dumps(a.get('arguments', {}), ensure_ascii=False)[:120]}:{str((r.get('error') or {}).get('message', ''))[:120]}")
            break
    comp = executor.execute_action("read_schematic_netlist", {"compact": True}, sid)
    actual = bdt.pin_map_from_compact(comp.get("value")) if comp.get("ok") else {}
    expected = bdt.pin_map_from_nets(plan["nets"])
    out["mismatch"] = bdt._full_mismatch(expected, actual)
    drc = executor.execute_action("run_sch_drc", {"strict": True}, sid)
    ds = drc_summary(drc.get("value"), set(expected))
    out["drc"] = {k: ds.get(k) for k in ("ok_effective", "ok_strict", "other_rule_counts", "floating_errors", "reason")}
    out["passed"] = bool(out["steps_ok"] and not out["mismatch"] and ds.get("ok_effective"))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tids", nargs="*")
    ap.add_argument("--all", action="store_true", help="验证全部 verified.placeable 模板")
    ap.add_argument("--sid", default=DEFAULT_SID)
    ap.add_argument("--json-out", default="", help="把逐模板结果汇总写到该路径")
    args = ap.parse_args(argv)
    tids = sorted(bdt.list_placeable_templates(bdt.LIB)) if args.all else args.tids
    if not tids:
        ap.error("需要模板 id 列表或 --all")
    n_ok = 0
    results = []
    for tid in tids:
        res = verify_one(tid, args.sid)
        results.append(res)
        n_ok += int(res["passed"])
        print(json.dumps(res, ensure_ascii=False), flush=True)
    print(f"VERIFY {n_ok}/{len(tids)} passed", flush=True)
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps({"sid": args.sid, "passed": n_ok, "total": len(tids), "results": results}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
