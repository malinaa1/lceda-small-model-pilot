"""对已经存盘的评测结果做真实重放（不重新推理）。

用途：评测器口径修正（例如 WRITE_ACTIONS 漏了语义动作导致 connect_pins 被 skip）
之后，用同一批模型输出在真实 EDA 里重新执行 + 重新判断言，避免 40 分钟的重新推理。

用法：
    python eval/replay_saved.py <session_id> runs/baseline_adapter_v3.json [--all]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.model_eval import _default_outline, evaluate_assertions, prepare, replay  # noqa: E402
from eval.runner import _clear_board  # noqa: E402


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("result_json")
    ap.add_argument("--all", action="store_true", help="重放全部题（默认只重放 readback 失败的）")
    args = ap.parse_args()

    tasks = {t["id"]: t for t in json.loads((ROOT / "eval" / "baseline_tasks.json").read_text(encoding="utf-8"))}
    src = Path(args.result_json)
    data = json.loads(src.read_text(encoding="utf-8"))
    sid = args.session_id

    for row in data["rows"]:
        task = tasks.get(row["id"])
        if task is None:
            print(f"skip {row['id']}: 任务定义缺失")
            continue
        if not args.all and row["readback_ok"]:
            continue
        if not row["parse_ok"] or row["schema_issues"] or not row["actions"]:
            print(f"skip {row['id']}: parse/schema 未过，无可重放动作")
            continue
        prepare(sid, task.get("pre"))
        if task["category"].startswith("pcb"):
            _default_outline(sid)
        rp = replay(sid, row["actions"])
        checks = evaluate_assertions(sid, task.get("assertions", []))
        row["replay"] = rp
        row["assertions"] = checks
        row["readback_ok"] = bool(checks) and all(c["passed"] for c in checks) and rp["executed"] > 0
        print(f"{row['id']} executed={rp['executed']} readback={row['readback_ok']}")
        for c in checks:
            if not c["passed"]:
                print("   FAIL", c.get("type"), json.dumps(c.get("detail"), ensure_ascii=False)[:180])
        _clear_board(sid)

    rows = data["rows"]
    total = len(rows)
    s = data["summary"]
    s["readback_rate"] = round(sum(r["readback_ok"] for r in rows) / total, 3)
    for cat in s["by_category"]:
        sub = [r for r in rows if r["category"] == cat]
        s["by_category"][cat]["readback"] = round(sum(r["readback_ok"] for r in sub) / len(sub), 3)
    out = src.with_name(src.stem + "_replay.json")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: s[k] for k in ("tasks", "parse_rate", "schema_rate", "action_match_rate", "readback_rate")}, ensure_ascii=False))
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
