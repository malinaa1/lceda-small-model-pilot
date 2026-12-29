"""实测 route_net / route_path 到底有没有在 PCB 上产生走线（真实 API 回读）。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from eval.runner import _clear_board  # noqa: E402

sid = sys.argv[1]
R1, D1 = "C5879572", "C2286"


def show(tag):
    tracks = executor.execute_action("get_pcb_tracks", {}, sid)
    v = tracks.get("value") or {}
    ts = v.get("tracks") if isinstance(v, dict) else v
    print(f"[{tag}] tracks ok={tracks.get('ok')} n={len(ts or [])} -> {json.dumps(ts, ensure_ascii=False)[:400]}")


_clear_board(sid)
executor.execute_action("set_board_outline", {"x": 1000, "y": 3000, "width": 3000, "height": 2000}, sid)
for lcsc, des in ((R1, "R1"), (D1, "D1")):
    r = executor.execute_action("place_footprint", {"lcsc": lcsc, "designator": des, "x": 0, "y": 0}, sid)
    print(f"place {des}: ok={r.get('ok')} err={r.get('error')}")
print("netlist:", json.dumps(executor.execute_action("get_pcb_netlist", {}, sid).get("value"), ensure_ascii=False)[:300])
executor.execute_action("move_component", {"designator": "R1", "x": 1800, "y": 2000}, sid)
executor.execute_action("move_component", {"designator": "D1", "x": 2600, "y": 2000}, sid)
show("before")

r = executor.execute_action("route_net", {"net_name": "LED_NET", "width": 10, "layer": 1}, sid)
print("route_net raw:", json.dumps(r, ensure_ascii=False)[:400])
show("after route_net")

r2 = executor.execute_action(
    "route_path",
    {"net": "LED_NET", "width": 10, "layer": 1, "points": [[1800, 2000], [1900, 2000], [2600, 2000]]},
    sid,
)
print("route_path raw:", json.dumps(r2, ensure_ascii=False)[:400])
show("after route_path")
