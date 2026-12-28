"""数据可执行性验收：把 data/toolcall_sft.jsonl 里教的每个动作，在真实 EDA 里跑一遍。

不信任"看起来对"，只认回读：每条样本清空画布 -> 按序执行 -> 记录每步 ok/error。
用法： python data/verify_dataset.py <session_id> [--limit N]
产出： runs/dataset_verify.json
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
from eval.model_eval import prepare  # noqa: E402
from eval.runner import _clear_board  # noqa: E402

SFT_FILE = ROOT / "data" / "toolcall_sft.jsonl"
OUT = ROOT / "runs" / "dataset_verify.json"
OUTLINE = {"x": 1000, "y": 3000, "width": 3000, "height": 2000}

PCB_HINTS = {"place_footprint", "move_component", "import_netlist", "route_net", "route_path",
             "add_via", "change_footprint", "get_pcb_components", "get_pcb_tracks", "get_pcb_vias",
             "get_pcb_polylines", "get_pcb_netlist", "export_gerber", "export_bom", "export_step",
             "run_drc", "get_drc_result"}


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("session_id")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    sid = args.session_id

    rows = [json.loads(x) for x in SFT_FILE.read_text(encoding="utf-8").splitlines() if x.strip()]
    if args.limit:
        rows = rows[: args.limit]

    results = []
    t0 = time.time()
    for i, row in enumerate(rows):
        acts = row["tools"]
        pre = row.get("pre")
        # 前置状态由数据自己声明：有 pre 就按它预置，没有就清空（PCB 类补默认板框）
        prepare(sid, pre)
        if pre is None and any(a["action"] in PCB_HINTS for a in acts):
            executor.execute_action("set_board_outline", dict(OUTLINE), sid)
        trace = []
        for a in acts:
            name = a["action"]
            res = executor.execute_action(name, a.get("arguments") or {}, sid)
            err = res.get("error")
            err = "" if err is None else str(err)
            trace.append({
                "action": name,
                "ok": bool(res.get("ok")),
                "error": err[:300] if not res.get("ok") else None,
            })
            if not res.get("ok"):
                break
        ok = all(t["ok"] for t in trace) and len(trace) == len(acts)
        results.append({"id": row["id"], "kind": row["kind"], "instruction": row["instruction"],
                        "steps": len(acts), "done": len(trace), "ok": ok, "trace": trace})
        print(f"[{i+1}/{len(rows)}] {row['id']} ok={ok} {len(trace)}/{len(acts)} "
              f"{'ERR:' + str(trace[-1]['error'])[:120] if not ok else ''}", flush=True)

    _clear_board(sid)
    ok_n = sum(r["ok"] for r in results)
    report = {
        "samples": len(results),
        "passed": ok_n,
        "failed": len(results) - ok_n,
        "rate": round(ok_n / len(results), 3) if results else 0,
        "elapsed_s": round(time.time() - t0, 1),
        "failures": [r for r in results if not r["ok"]],
        "rows": results,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n== {ok_n}/{len(results)} 条样本全部动作可执行 ==")
    return 0 if ok_n == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
