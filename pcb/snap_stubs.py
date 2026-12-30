"""焊盘补脚：把"停在栅格点上、没落到焊盘中心"的走线，用一小段铜接到焊盘。

根因（实测）：route.py 的 terminal_cells 选的是焊盘附近可走的栅格点，path_to_segments
直接以该栅格点为端点，于是末段离焊盘中心 17~36mil —— 铜看得见、电不连。EDA 飞线和
离线连通性都判它没接上。

做法：对每个焊盘，找同网走线里离它最近的端点；若距离 > 焊盘半径的 0.7 倍，就补一小段
从该端点到焊盘中心的铜。补脚只做加法，不动原有布线。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAX_STUB = 90.0  # mil，超过这个距离说明该网根本没布过来，应重布而不是补脚


def main() -> int:
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "runs" / "pcb_route_v8.json"

    tracks = st["tracks"]
    vias = st["vias"]

    ends = {}
    for t in tracks:
        ends.setdefault(t["net"], []).append((t["x1"], t["y1"], t["layer"]))
        ends.setdefault(t["net"], []).append((t["x2"], t["y2"], t["layer"]))
    for v in vias:
        ends.setdefault(v["net"], []).append((v["x"], v["y"], 1))
        ends.setdefault(v["net"], []).append((v["x"], v["y"], 2))

    stubs = []
    far = []
    for c in st["components"]:
        for p in c["pads"]:
            net = p.get("net")
            if not net:
                continue
            half = max(p["w"], p["h"]) / 2.0
            best = None
            for (x, y, L) in ends.get(net, []):
                d = math.hypot(x - p["x"], y - p["y"])
                if best is None or d < best[0]:
                    best = (d, x, y, L)
            if best is None:
                far.append((f"{c['designator']}.{p['num']}", net, None))
                continue
            d, x, y, L = best
            if d <= half * 0.7 or d == 0:
                continue
            if d > MAX_STUB:
                far.append((f"{c['designator']}.{p['num']}", net, round(d, 1)))
                continue
            layer = 1 if p.get("layer") in (1, 12, None) else p["layer"]
            stubs.append([net, layer, x, y, p["x"], p["y"], 10])

    segs = [[t["net"], t["layer"], t["x1"], t["y1"], t["x2"], t["y2"], t.get("w", 10)]
            for t in tracks]
    vias_out = [[v["net"], 1, v["x"], v["y"]] for v in vias]
    out = {
        "segments": segs + stubs,
        "vias": vias_out,
        "stubs": len(stubs),
        "too_far": far,
        "base_segments": len(segs),
    }
    dst.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")

    print(f"底铜 {len(segs)} 段 / 过孔 {len(vias_out)} 个 / 补脚 {len(stubs)} 段")
    if far:
        print(f"!! {len(far)} 个焊盘最近的铜也超过 {MAX_STUB:.0f}mil，需要重布：")
        for f in far[:12]:
            print("   ", f)
    print("→", dst)
    return 0 if not far else 3


if __name__ == "__main__":
    raise SystemExit(main())
