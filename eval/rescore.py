"""用宽松解析器复算基线：不重新推理（省 GPU），但每一步动作仍在真实 EDA 里回放验收。

输入：runs/baseline_base.json（已存的模型原始输出 raw）
输出：runs/baseline_base_rescored.json

用法：
    python eval/rescore.py <session_id> [--src runs/baseline_base.json] [--out ...]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as ME  # noqa: E402


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--src", default=str(ROOT / "runs" / "baseline_base.json"))
    ap.add_argument("--out", default=str(ROOT / "runs" / "baseline_base_rescored.json"))
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "baseline_tasks.json"))
    args = ap.parse_args()

    src = json.loads(Path(args.src).read_text(encoding="utf-8"))
    rows = src["rows"]
    task_by_id = {t["id"]: t for t in json.loads(Path(args.tasks).read_text(encoding="utf-8"))}
    sid = args.session_id

    out_rows = []
    t0 = time.time()
    for i, r in enumerate(rows):
        task = task_by_id[r["id"]]
        actions, parse_err = ME.parse_actions(r["raw"])
        issues: list[str] = []
        if actions is not None:
            for a in actions:
                issues.extend(ME.validate_action(a))
        replay_info = {"trace": [], "executed": 0}
        checks: list[dict] = []
        if actions is not None and not issues:
            ME.prepare(sid, task.get("pre"))
            if task["category"].startswith("pcb"):
                ME._default_outline(sid)
            replay_info = ME.replay(sid, actions)
            checks = ME.evaluate_assertions(sid, task.get("assertions", []))
            ME._clear_board(sid)
        else:
            # 只补断言里能离线判断的（例如查询类必须真的执行才有意义，一律记失败）
            checks = [{"type": "skipped", "passed": False, "detail": "动作不可执行"}]
        emitted = [a.get("action") for a in (actions or []) if isinstance(a, dict)]
        expected = task.get("expect_actions", [])
        row = {
            "id": r["id"],
            "category": r["category"],
            "instruction": r["instruction"],
            "raw": r["raw"],
            "parse_ok": actions is not None,
            "parse_kind": parse_err or "ok",
            "parse_error": None if actions is not None else parse_err,
            "actions": actions,
            "emitted_actions": emitted,
            "expected_actions": expected,
            "schema_issues": issues,
            "schema_ok": actions is not None and not issues,
            "action_match": Counter(emitted) == Counter(expected) if actions is not None else False,
            "replay": replay_info,
            "assertions": checks,
            "readback_ok": bool(checks) and all(c["passed"] for c in checks) and replay_info["executed"] > 0,
        }
        out_rows.append(row)
        print(
            f"[{i+1}/{len(rows)}] {r['id']} parse={row['parse_ok']} kind={row['parse_kind']} "
            f"schema={row['schema_ok']} match={row['action_match']} readback={row['readback_ok']} "
            f"emitted={emitted}",
            flush=True,
        )

    total = len(out_rows)
    summary = {
        "model": src["summary"].get("model"),
        "tasks": total,
        "elapsed_s": round(time.time() - t0, 1),
        "parse_rate": round(sum(r["parse_ok"] for r in out_rows) / total, 3),
        "schema_rate": round(sum(r["schema_ok"] for r in out_rows) / total, 3),
        "action_match_rate": round(sum(r["action_match"] for r in out_rows) / total, 3),
        "readback_rate": round(sum(r["readback_ok"] for r in out_rows) / total, 3),
        "by_category": {},
    }
    for cat in sorted({r["category"] for r in out_rows}):
        sub = [r for r in out_rows if r["category"] == cat]
        summary["by_category"][cat] = {
            "n": len(sub),
            "parse": round(sum(r["parse_ok"] for r in sub) / len(sub), 3),
            "schema": round(sum(r["schema_ok"] for r in sub) / len(sub), 3),
            "match": round(sum(r["action_match"] for r in sub) / len(sub), 3),
            "readback": round(sum(r["readback_ok"] for r in sub) / len(sub), 3),
        }
    Path(args.out).write_text(
        json.dumps({"summary": summary, "rows": out_rows}, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
