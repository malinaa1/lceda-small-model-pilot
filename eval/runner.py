"""评测回放器：在真实 EDA 中执行任务动作序列，用闸门打分，并清理测试器件。"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor
from actions.guard_gate import GateConfig, run_sequence


def _cleanup_designators(session_id: str, designators: list[str]) -> dict[str, Any]:
    removed: dict[str, list[str]] = {"pcb": [], "schematic": []}

    pcb = executor.execute_action("get_pcb_components", {}, session_id)
    if pcb.get("ok"):
        pcb_ids = [
            c["primitiveId"]
            for c in pcb.get("value", {}).get("items", [])
            if c.get("designator") in designators
        ]
        if pcb_ids:
            executor.execute_action("delete_primitives", {"type": "component", "primitiveIds": pcb_ids}, session_id)
            removed["pcb"] = pcb_ids

    sch = executor.execute_action("get_schematic_components", {}, session_id)
    if sch.get("ok"):
        sch_ids = [
            c["primitiveId"]
            for c in sch.get("value", {}).get("items", [])
            if c.get("designator") in designators
        ]
        if sch_ids:
            executor.execute_action(
                "delete_schematic_primitives", {"type": "component", "primitiveIds": sch_ids}, session_id
            )
            removed["schematic"] = sch_ids

    return removed


def run_task(
    session_id: str,
    task: dict[str, Any],
    cleanup_designators: list[str] | None = None,
) -> dict[str, Any]:
    gate_cfg = GateConfig(**(task.get("gate") or {}))
    result = run_sequence(session_id, task.get("steps", []), gate_cfg)

    cleanup = {
        "requested_designators": cleanup_designators or task.get("cleanup_designators", []),
        "removed": {},
    }
    if cleanup["requested_designators"]:
        cleanup["removed"] = _cleanup_designators(session_id, cleanup["requested_designators"])

    return {
        "task_id": task.get("id"),
        "ok": result.get("ok"),
        "aborted": result.get("aborted"),
        "steps": result.get("steps"),
        "gate": result.get("gate"),
        "verifier_report": result.get("verifier_report"),
        "cleanup": cleanup,
    }


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    tasks_file = ROOT / "eval" / "tasks.json"
    tasks = json.loads(tasks_file.read_text(encoding="utf-8"))
    session_id = sys.argv[1] if len(sys.argv) > 1 else "574959b6-3e34-421e-bcbc-87fb8f1342f8"

    results = []
    for task in tasks:
        results.append(run_task(session_id, task))

    out_file = ROOT / "eval" / "last_run.json"
    out_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
