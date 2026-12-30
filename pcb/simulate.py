"""离线推演：把"计划要写的铜"当成板上真铜，先算连通性，再决定要不要写进 EDA。

这样每轮布线迭代只花几秒本地算力，不用反复打 EDA 往返（用户的电脑还要带得动）。

用法:
    python pcb\simulate.py runs\pcb_state_v7c.json runs\pcb_route_v8.json
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable


def main() -> int:
    state_p, route_p = sys.argv[1], sys.argv[2]
    st = json.loads(Path(state_p).read_text(encoding="utf-8"))
    rt = json.loads(Path(route_p).read_text(encoding="utf-8"))

    segs = rt["segments"]
    vias = rt["vias"]
    synth = {
        "components": st["components"],
        "tracks": [
            {"net": s[0], "layer": int(s[1]), "x1": s[2], "y1": s[3], "x2": s[4], "y2": s[5],
             "w": s[6] if len(s) > 6 else 10}
            for s in segs
        ],
        "vias": [{"net": v[0], "x": v[2], "y": v[3], "d": 24} for v in vias],
        "outline": st.get("outline"),
        "units": st.get("units"),
    }
    tmp = ROOT / "runs" / "_synth_state.json"
    tmp.write_text(json.dumps(synth), encoding="utf-8")

    out_json = ROOT / "runs" / "pcb_connect_sim.json"
    p = subprocess.run(
        [PY, str(ROOT / "pcb" / "connect.py"), str(tmp), "--step", "2.5", "--json", str(out_json)],
        capture_output=True, text=True, encoding="utf-8",
    )
    tail = [ln for ln in (p.stdout or "").splitlines() if not ln.startswith("D:\\")]
    for ln in tail:
        print(ln)
    if p.returncode != 0:
        print(p.stderr[-800:])
    return p.returncode


if __name__ == "__main__":
    raise SystemExit(main())
