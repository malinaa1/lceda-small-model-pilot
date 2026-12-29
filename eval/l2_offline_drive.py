"""离线批量验证器：不加载模型，直接把题目的动作序列 replay 到真实 EDA，再按断言验收。

用途有两个：
  1. 探服务端执行层的几何边界（避障是否够用），不占显存、不吃 GPU；
  2. 每题开跑前把原理图清空，保证题与题之间不互相污染。

跑法：python eval/l2_offline_drive.py <sid> --task L2_03 --out runs/l2_offline.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval import model_eval as me  # noqa: E402


def _count_components(sid: str) -> int:
    comps = (executor.execute_action("get_schematic_components", {}, sid).get("value") or {})
    return len([c for c in comps.get("items", []) if c.get("componentType") != "sheet"])


def clear_schematic(sid: str, tries: int = 6) -> dict:
    """清空当前原理图，并回读确认真的清干净了。

    实测（L2_06 v4）：删除是异步生效的。删完立刻放新器件，旧器件还没消失，
    EDA 会把新器件重新编号成 C5/U3 之类，结果是两套电路叠在同一张图上。
    所以这里必须"删 → 等 → 回读确认为 0"，不达标就再来一轮，
    而不是拿到 delete 接口的 ok 就当清完了。
    """
    removed = {"component": 0, "wire": 0, "netlabel": 0, "rounds": 0, "confirmed": False}
    for attempt in range(tries):
        removed["rounds"] = attempt + 1
        comps = (executor.execute_action("get_schematic_components", {}, sid).get("value") or {})
        ids = [c["primitiveId"] for c in comps.get("items", []) if c.get("componentType") != "sheet"]
        wires = (executor.execute_action("get_schematic_wires", {}, sid).get("value") or {})
        wids = [w["primitiveId"] for w in wires.get("items", []) if w.get("primitiveId")]
        if not ids and not wids:
            removed["confirmed"] = True
            return removed
        if ids:
            r = executor.execute_action(
                "delete_schematic_primitives", {"type": "component", "primitiveIds": ids}, sid
            )
            if r.get("ok"):
                removed["component"] += len(ids)
        if wids:
            r = executor.execute_action(
                "delete_schematic_primitives", {"type": "wire", "primitiveIds": wids}, sid
            )
            if r.get("ok"):
                removed["wire"] += len(wids)
        time.sleep(1.2)
    removed["confirmed"] = _count_components(sid) == 0
    return removed


def run_task(sid: str, task: dict, clear: bool) -> dict:
    started = time.time()
    cleared = clear_schematic(sid) if clear else None
    trace = []
    for i, act in enumerate(task["actions"], 1):
        name = act.get("action")
        args = act.get("arguments") or act.get("args") or {}
        res = executor.execute_action(name, args, sid)
        trace.append(
            {
                "step": i,
                "action": name,
                "args": args,
                "ok": bool(res.get("ok")),
                "error": res.get("error"),
                "value": res.get("value") if not res.get("ok") else None,
            }
        )
    assertions = me.evaluate_assertions(sid, task["assertions"])
    return {
        "task": task["id"],
        "cleared": cleared,
        "steps": len(task["actions"]),
        "steps_ok": sum(1 for t in trace if t["ok"]),
        "netlist": me._netlist_pins(sid),
        "assertions": assertions,
        "passed": all(a["passed"] for a in assertions),
        "seconds": round(time.time() - started, 1),
        "trace": trace,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--task", default=None, help="只跑指定题号（前缀匹配）")
    ap.add_argument("--tasks-file", default=str(ROOT / "eval" / "l2_tasks.json"))
    ap.add_argument("--out", default=str(ROOT / "runs" / "l2_offline.json"))
    ap.add_argument("--no-clear", action="store_true")
    args = ap.parse_args()

    tasks = json.loads(Path(args.tasks_file).read_text(encoding="utf-8"))
    if args.task:
        tasks = [t for t in tasks if t["id"].startswith(args.task)]
        if not tasks:
            print("没有匹配的题目:", args.task)
            return 2

    results = []
    for task in tasks:
        r = run_task(args.session_id, task, clear=not args.no_clear)
        results.append(r)
        bad = [a["type"] for a in r["assertions"] if not a["passed"]]
        print(
            f"{r['task']}: steps {r['steps_ok']}/{r['steps']} ok, "
            f"{'PASS' if r['passed'] else 'FAIL ' + str(bad)}, {r['seconds']}s"
        )
        for t in r["trace"]:
            if not t["ok"]:
                print(f"    step{t['step']} {t['action']} -> {t['error']}")
        Path(args.out).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")

    print("RESULT:", sum(1 for r in results if r["passed"]), "/", len(results), "PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
