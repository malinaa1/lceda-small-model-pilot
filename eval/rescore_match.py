"""对已跑完的评测结果重算 action_match（不重新推理、不动 EDA）。

用途：评测器的动作匹配逻辑修正后，用存下来的 raw/emitted 复算，避免"改了判定就
必须重跑 1 小时"的浪费；readback 仍是当时真实回放得到的断言结果，不做任何改写。

用法：
    python eval/rescore_match.py runs/baseline_adapter.json [更多文件...]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.model_eval import _actions_match  # noqa: E402


def rescore(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = data["rows"]
    for r in rows:
        expected = r.get("expected_actions") or []
        emitted = r.get("emitted_actions") or []
        if r.get("actions") is None:
            r["action_match"] = False
            r["extra_actions"] = []
            continue
        ok, extra = _actions_match(expected, emitted)
        r["action_match"] = ok
        r["extra_actions"] = extra

    total = len(rows)
    summary = data["summary"]
    summary["action_match_rate"] = round(sum(r["action_match"] for r in rows) / total, 3)
    summary["redundant_rate"] = round(sum(bool(r.get("extra_actions")) for r in rows) / total, 3)
    by_cat: dict[str, dict] = {}
    for cat in sorted({r["category"] for r in rows}):
        sub = [r for r in rows if r["category"] == cat]
        by_cat[cat] = {
            "n": len(sub),
            "parse": round(sum(r["parse_ok"] for r in sub) / len(sub), 3),
            "schema": round(sum(r["schema_ok"] for r in sub) / len(sub), 3),
            "match": round(sum(r["action_match"] for r in sub) / len(sub), 3),
            "readback": round(sum(r["readback_ok"] for r in sub) / len(sub), 3),
        }
    summary["by_category"] = by_cat
    summary["note"] = "action_match 已用覆盖式判定复算；readback 保持当时的真实回放结果"
    out = path.with_name(path.stem + "_rescored.json")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"{path.name} -> {out.name}  match={summary['action_match_rate']} "
        f"readback={summary['readback_rate']} redundant={summary['redundant_rate']}"
    )
    return summary


if __name__ == "__main__":
    for p in sys.argv[1:]:
        rescore(Path(p))
