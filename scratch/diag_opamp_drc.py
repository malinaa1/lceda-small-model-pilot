"""诊断 opamp_lm358_noninv_gain2 真机 DRC 的 NETOBJECTONGRID×2 具体对象。

用法: python scratch/diag_opamp_drc.py [--sid SID]
流程: clean_board → 按 binder 重放 → run_sch_drc(strict) → 打印违规对象坐标。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import build_traj_v2 as v2mod  # noqa: E402
import build_draw_traj as bdt  # noqa: E402
from actions import executor  # noqa: E402
from template import binder  # noqa: E402

SID = "687c8d19-2cb3-4928-b63e-1cf61959ca6c"
TID = "opamp_lm358_noninv_gain2"


def _walk_find_rules(node, out, path=""):
    """在任意嵌套结构里找带 ruleName/name 的违规条目。"""
    if isinstance(node, dict):
        name = node.get("ruleName") or node.get("rule") or node.get("name") or node.get("type")
        if isinstance(name, str) and ("GRID" in name.upper() or "ONGRID" in name.upper()):
            out.append((path, node))
        for k, v in node.items():
            _walk_find_rules(v, out, f"{path}/{k}")
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_find_rules(v, out, f"{path}[{i}]")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tids", nargs="*", default=[TID])
    ap.add_argument("--sid", default=SID)
    args = ap.parse_args(argv)
    sid = args.sid
    for tid in (args.tids or [TID]):
        t = json.loads((bdt.LIB / f"{tid}.json").read_text(encoding="utf-8"))
        plan = binder.bind(tid, template=t)
        print("=====", tid, "clean:", v2mod.clean_board(sid))
        for a in list(plan["places"]) + list(plan["steps"]):
            r = executor.execute_action(a["action"], a.get("arguments", {}), sid)
            if not r.get("ok"):
                print("STEP FAIL", a["action"], json.dumps(a.get("arguments", {}), ensure_ascii=False)[:120], r.get("error"))
        drc = executor.execute_action("run_sch_drc", {"strict": True}, sid)
        val = drc.get("value")
        print("drc ok:", drc.get("ok"), "type:", type(val).__name__)
        details = (val or {}).get("details") if isinstance(val, dict) else None
        print("details:")
        for d in details or []:
            print("  ", json.dumps(d, ensure_ascii=False)[:400])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
