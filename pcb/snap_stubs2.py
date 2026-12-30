"""焊盘精确补脚（只输出补脚段，不动已有铜）。

实测依据：EDA DRC 在已铺铜的板上仍报 51 条 `No Connection`（obj 是 line），
位置离焊盘中心 22~27mil —— 就是末段停在栅格点上、差一点没压住焊盘。
真实板子允许"线端落在焊盘内任意位置"，但必须真压住；这里按 3mil 容差把
最近的同网端点用一小段铜直连焊盘中心，并做异网/异盘冲突检查，绝不用短路换连通。

用法：python pcb\\snap_stubs2.py <state.json> <out.json> [MAX=60]
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pcb.route as route  # noqa: E402

TOL = 3.0


def main() -> int:
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    dst = Path(sys.argv[2])
    MAX = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0

    tracks = st["tracks"]
    audio = []
    ends = {}
    for t in tracks:
        ends.setdefault(t["net"], []).append((t["x1"], t["y1"], t["layer"]))
        ends.setdefault(t["net"], []).append((t["x2"], t["y2"], t["layer"]))
    for v in st["vias"]:
        ends.setdefault(v["net"], []).append((v["x"], v["y"], 1))

    all_pads = []
    for c in st["components"]:
        for p in c.get("pads", []):
            if p.get("net"):
                all_pads.append((p["net"], p["x"], p["y"]))

    stubs, skipped, far = [], [], []
    for c in st["components"]:
        for p in c.get("pads", []):
            net = p.get("net")
            if not net:
                continue
            half = max(p["w"], p["h"]) / 2.0
            best = None
            for (x, y, L) in ends.get(net, []):
                d = math.hypot(x - p["x"], y - p["y"])
                if best is None or d < best[0]:
                    best = (d, x, y, L)
            tag = f"{c['designator']}.{p['num']}"
            if best is None:
                far.append((tag, net, None))
                continue
            d, x, y, L = best
            if d <= TOL:
                continue
            if d > MAX:
                far.append((tag, net, round(d, 1)))
                continue
            layer = 1 if L in (1, 12, None) else L
            # 冲突检查：不压异网焊盘/异网铜
            if route._seg_hits_foreign(layer, x, y, p["x"], p["y"], net, all_pads):
                skipped.append((tag, net, "压异网焊盘"))
                continue
            if route._seg_hits_tracks(layer, x, y, p["x"], p["y"], net):
                skipped.append((tag, net, "压异网铜"))
                continue
            stubs.append([net, layer, x, y, p["x"], p["y"], 10])

    out = {"segments": stubs, "vias": [], "stubs": len(stubs), "far": far, "skipped": skipped}
    dst.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"补脚 {len(stubs)} 段（容差 {TOL}mil，上限 {MAX:.0f}mil）")
    if skipped:
        print(f"!! 跳过 {len(skipped)}：") ; [print("   ", s) for s in skipped[:10]]
    if far:
        print(f"!! {len(far)} 个焊盘无同网铜："); [print("   ", f) for f in far[:12]]
    print("→", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
