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


def _clear_decor(session_id: str, removed: dict[str, list[str]]) -> None:
    """删掉装饰图元（标题/注释文字、虚线分区框）。放在本轮清理最前面做：器件/导线大批删除
    后编辑器有瞬时重绘，此时 getAll 可能短暂返回空，漏删的框会残留到下一张图（已实锤）。"""
    for key, api_name, del_type in (
        ("texts", "sch_PrimitiveText", "text"),
        ("rects", "sch_PrimitiveRectangle", "rectangle"),
    ):
        js = (
            "const items = await eda.%s.getAll();"
            "const ids = (items||[]).map(x => x.primitiveId).filter(Boolean);"
            "return {ids};" % api_name
        )
        res = executor.invoke(session_id, js, {}, timeout_ms=15000)
        ids = ((res.get("value") or {}).get("ids") if res.get("ok") else None) or []
        if ids:
            executor.execute_action("delete_schematic_primitives", {"type": del_type, "primitiveIds": ids}, session_id)
            removed[key] = ids


def _clear_board_once(session_id: str) -> dict[str, Any]:
    removed: dict[str, list[str]] = {
        "pcb": [],
        "schematic": [],
        "tracks": [],
        "vias": [],
        "wires": [],
        "texts": [],
        "rects": [],
    }

    _clear_decor(session_id, removed)

    pcb = executor.execute_action("get_pcb_components", {}, session_id)
    if pcb.get("ok"):
        pcb_ids = [c["primitiveId"] for c in pcb.get("value", {}).get("items", [])]
        if pcb_ids:
            executor.execute_action("delete_primitives", {"type": "component", "primitiveIds": pcb_ids}, session_id)
            removed["pcb"] = pcb_ids

    sch = executor.execute_action("get_schematic_components", {}, session_id)
    if sch.get("ok"):
        sch_ids = [
            c["primitiveId"]
            for c in sch.get("value", {}).get("items", [])
            if c.get("componentType") != "sheet"
        ]
        if sch_ids:
            executor.execute_action(
                "delete_schematic_primitives", {"type": "component", "primitiveIds": sch_ids}, session_id
            )
            removed["schematic"] = sch_ids

    wires = executor.execute_action("get_schematic_wires", {}, session_id)
    if wires.get("ok"):
        wire_ids = [w["primitiveId"] for w in wires.get("value", {}).get("items", [])]
        if wire_ids:
            executor.execute_action(
                "delete_schematic_primitives", {"type": "wire", "primitiveIds": wire_ids}, session_id
            )
            removed["wires"] = wire_ids

    tracks = executor.execute_action("get_pcb_tracks", {}, session_id)
    if tracks.get("ok"):
        track_ids = [t["primitiveId"] for t in tracks.get("value", {}).get("items", [])]
        if track_ids:
            executor.execute_action("delete_primitives", {"type": "line", "primitiveIds": track_ids}, session_id)
            removed["tracks"] = track_ids

    vias = executor.execute_action("get_pcb_vias", {}, session_id)
    if vias.get("ok"):
        via_ids = [v["primitiveId"] for v in vias.get("value", {}).get("items", [])]
        if via_ids:
            executor.execute_action("delete_primitives", {"type": "via", "primitiveIds": via_ids}, session_id)
            removed["vias"] = via_ids

    return removed


def _clear_board(session_id: str) -> dict[str, Any]:
    """清板并复核：单次删除后偶发残留（EDA 删除有延迟/级联），循环到彻底干净或最多 4 次。"""
    merged: dict[str, list[str]] = {"pcb": [], "schematic": [], "tracks": [], "vias": [], "wires": [], "texts": [], "rects": []}
    for i in range(4):
        rem = _clear_board_once(session_id)
        any_removed = False
        for k, v in rem.items():
            if v:
                merged[k].extend(v)
                any_removed = True
        if not any_removed:
            break
    merged["passes"] = []
    return merged


def run_task(
    session_id: str,
    task: dict[str, Any],
    keep: bool = False,
) -> dict[str, Any]:
    gate_cfg = GateConfig(**(task.get("gate") or {}))
    result = run_sequence(session_id, task.get("steps", []), gate_cfg)

    cleanup = {
        "mode": task.get("cleanup_mode", "clear_board"),
        "removed": {},
    }
    if keep:
        cleanup["mode"] = "keep"
    if cleanup["mode"] == "clear_board":
        cleanup["removed"] = _clear_board(session_id)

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
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keep = "--keep" in sys.argv
    session_id = args[0] if args else "574959b6-3e34-421e-bcbc-87fb8f1342f8"

    results = []
    for task in tasks:
        results.append(run_task(session_id, task, keep=keep))

    out_file = ROOT / "eval" / "last_run.json"
    out_file.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
