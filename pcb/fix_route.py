"""把"还断着"的网做一次定向重布：只布这几网，其余段当成既成事实（fixed）。

和完整重布的区别：不动已经通的网，风险小、跑得快；布线器仍然用同一套栅格 A*。
跑完先离线推演连通性（pcb/simulate.py），通了才写 EDA。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb import repair as RP  # noqa: E402


def main() -> int:
    state_p = Path(sys.argv[1])
    box_p = Path(sys.argv[2])
    base_p = Path(sys.argv[3])
    out_p = Path(sys.argv[4]) if len(sys.argv) > 4 else ROOT / "runs" / "pcb_route_v9.json"
    only = set(sys.argv[5].split(",")) if len(sys.argv) > 5 else None

    state = json.loads(state_p.read_text(encoding="utf-8"))
    box = tuple(json.loads(box_p.read_text(encoding="utf-8"))["box"])
    base = json.loads(base_p.read_text(encoding="utf-8"))

    base_segs = [tuple(s) for s in base["segments"]]
    base_vias = [tuple(v) for v in base["vias"]]

    if only is None:
        con = json.loads((ROOT / "runs" / "pcb_connect_sim.json").read_text(encoding="utf-8"))
        only = set(con.get("disconnected", {}))
        print("待重布网络：", sorted(only))

    res = RP.route_subset(state, box, only, base_segs, [])
    new_segs = res["segments"][len(base_segs):]
    print(f"新布：段 {len(new_segs)} 过孔 {len(res['vias'])} 未布 {len(res['failed'])} 铜桥 {len(res['bridged'])}")
    for f in res["failed"][:10]:
        print("   未布", f)

    merged = {
        "segments": base_segs + [list(s) + [10] if len(s) == 6 else list(s) for s in new_segs],
        "vias": base_vias + [[v[0], 1, v[2], v[3]] if len(v) >= 4 else list(v) for v in res["vias"]],
        "rerouted": sorted(only),
    }
    out_p.write_text(json.dumps(merged, ensure_ascii=False), encoding="utf-8")
    print(f"→ {out_p}  总段 {len(merged['segments'])} 总过孔 {len(merged['vias'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
