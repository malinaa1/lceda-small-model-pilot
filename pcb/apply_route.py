"""把布线结果批量写进 EDA（分段下发，避免单次 invoke 超时）。

用法: python pcb/apply_route.py <sid> [runs/pcb_route.json] [chunk]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

JS = (ROOT / "pcb" / "apply_route.js").read_text(encoding="utf-8")


def apply(sid: str, route_file: str | Path, chunk: int = 120) -> dict:
    data = json.loads(Path(route_file).read_text(encoding="utf-8"))
    segs = [list(s) for s in data["segments"]]
    vias = [list(v) for v in data["vias"]]
    total = {"lines": 0, "vias": 0}
    errors = []
    for i in range(0, len(segs), chunk):
        part = segs[i:i + chunk]
        r = executor.invoke(sid, JS, {"segments": part, "vias": []}, 240000)
        if not r.get("ok"):
            errors.append(r.get("error"))
            continue
        total["lines"] += r["value"]["created"]["lines"]
        errors.extend(r["value"]["errors"])
        print(f"  段 {i + len(part)}/{len(segs)} 累计 {total['lines']}")
    for i in range(0, len(vias), chunk):
        part = vias[i:i + chunk]
        r = executor.invoke(sid, JS, {"segments": [], "vias": part}, 120000)
        if not r.get("ok"):
            errors.append(r.get("error"))
            continue
        total["vias"] += r["value"]["created"]["vias"]
    return {"total": total, "errors": errors[:8], "errorCount": len(errors)}


def main() -> int:
    sid = sys.argv[1]
    rf = sys.argv[2] if len(sys.argv) > 2 else ROOT / "runs" / "pcb_route.json"
    chunk = int(sys.argv[3]) if len(sys.argv) > 3 else 120
    v = apply(sid, rf, chunk)
    print("写入：", v["total"], "错误", v["errorCount"])
    for e in v["errors"]:
        print("  ", e)
    return 0 if v["errorCount"] == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
