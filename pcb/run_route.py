"""在当前布局上跑布线器：state + place(box) -> route json。

用法: python pcb\\run_route.py runs\\pcb_state_floor.json runs\\pcb_place_floor.json runs\\pcb_route_v16.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb.route import route  # noqa: E402


def main() -> int:
    st_p = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs" / "pcb_state_floor.json"
    pl_p = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "runs" / "pcb_place_floor.json"
    out_p = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "runs" / "pcb_route_v16.json"
    st = json.loads(st_p.read_text(encoding="utf-8"))
    box = tuple(json.loads(pl_p.read_text(encoding="utf-8"))["box"])
    out = route(st, box)
    out_p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    bynet: dict[str, int] = {}
    for s in out["segments"]:
        bynet[s[0]] = bynet.get(s[0], 0) + 1
    print(f"板框 {box}  栅格 {out['grid']['nx']}x{out['grid']['ny']}x2")
    print(f"段 {len(out['segments'])} / 过孔 {len(out['vias'])} / 失败边 {len(out['failed'])} / 桥接 {len(out['bridged'])}")
    print("tech:", out["tech"])
    print("各网络段数:", dict(sorted(bynet.items(), key=lambda kv: -kv[1])))
    for f in out["failed"][:12]:
        print("  未布通", f["net"], [round(v) for v in f["from"]], "->", [round(v) for v in f["to"]])
    print("→", out_p)
    return 0 if not out["failed"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
