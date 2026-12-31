"""把布线结果批量写进 EDA（分段下发 + 漏段多轮补写，避免单次 invoke 超时与漏连）。"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

JS = (ROOT / "pcb" / "apply_route.js").read_text(encoding="utf-8")


def apply(sid: str, route_file: str | Path, chunk: int = 50, max_pass: int = 4) -> dict:
    data = json.loads(Path(route_file).read_text(encoding="utf-8"))
    pending = [list(s) for s in data["segments"]]
    vias = [list(v) for v in data["vias"]]
    total = {"lines": 0, "vias": 0}
    errors: list = []

    for pass_i in range(max_pass):
        if not pending:
            break
        nxt: list = []
        for i in range(0, len(pending), chunk):
            part = pending[i:i + chunk]
            r = executor.invoke(sid, JS, {"segments": part, "vias": []}, 180000)
            if not r.get("ok") or not r.get("value"):
                nxt.extend(part)
                continue
            val = r["value"]
            total["lines"] += val["created"]["lines"]
            nxt.extend(val.get("failedLines") or [])
        pending = nxt
        print(f"  第 {pass_i + 1} 轮后累计写入 {total['lines']}，剩余未写 {len(pending)}", flush=True)
        if pending:
            time.sleep(2.0)

    for i in range(0, len(vias), chunk):
        part = vias[i:i + chunk]
        r = executor.invoke(sid, JS, {"segments": [], "vias": part}, 120000)
        if r.get("ok") and r.get("value"):
            total["vias"] += r["value"]["created"]["vias"]
            errors.extend(r["value"].get("errors") or [])
    return {"total": total, "unwrittenLines": pending, "errors": errors[:8], "errorCount": len(pending) + len(errors)}


def main() -> int:
    sid = sys.argv[1]
    rf = sys.argv[2] if len(sys.argv) > 2 else ROOT / "runs" / "pcb_route.json"
    chunk = int(sys.argv[3]) if len(sys.argv) > 3 else 50
    v = apply(sid, rf, chunk)
    print("写入：", v["total"], "未写段数：", len(v["unwrittenLines"]))
    return 0 if v["errorCount"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
