"""收口闭环：补焊盘脚 + 定向重布 + 连通性推演，直到每网都成一片。

一轮 = 
  1) 补脚：走线端点没落到焊盘中心的，补一小段到焊盘中心；
  2) 推演：离线栅格化判连通，列出还断着的网；
  3) 定向重布：只给断网加铜（其余段固定），回到 1。

每轮只在内存里算，不碰 EDA；收敛后输出一份可直接写板的 route json。
用法:
    python pcb\\close_loop.py runs\\pcb_state_v7c.json runs\\pcb_place_v7.json runs\\pcb_route_v9.json runs\\pcb_route_v10.json [轮数]
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb import connect as C  # noqa: E402
from pcb import repair as RP  # noqa: E402

MAX_STUB = 260.0


def _stub_ok(p, x, y, pads, segs):
    """补脚也是铜：不许压异网焊盘、不许贴异网走线。

    放宽补脚长度（120→260mil）是为了救 R4.2 这种"被同排电阻围住、只能从缝里够到"
    的脚；但不做几何校验就是拿短路换连通，所以每条补脚先在离线几何上验一遍。
    """
    from pcb import route as R

    all_pads = [(q["x"], q["y"], q["net"]) for q in pads]
    a = {"x": x, "y": y, "w": 0.0, "h": 0.0}
    b = {"x": p["x"], "y": p["y"], "w": p["w"], "h": p["h"]}
    if R._seg_hits_foreign(a, b, all_pads, p["net"]):
        return False
    if R._seg_hits_tracks(a, b, [tuple(s) for s in segs], p["net"]):
        return False
    return True


def compute_stubs(pads, segs, vias):
    ends = {}
    for s in segs:
        ends.setdefault(s[0], []).append((s[2], s[3], int(s[1])))
        ends.setdefault(s[0], []).append((s[4], s[5], int(s[1])))
    for v in vias:
        ends.setdefault(v[0], []).append((v[2], v[3], 1))
        ends.setdefault(v[0], []).append((v[2], v[3], 2))

    stubs, far = [], []
    for p in pads:
        net = p["net"]
        if not net:
            continue
        best = None
        for (x, y, L) in ends.get(net, []):
            d = math.hypot(x - p["x"], y - p["y"])
            if best is None or d < best[0]:
                best = (d, x, y, L)
        if best is None:
            far.append((p["key"], net, None))
            continue
        d, x, y, L = best
        if d <= p["half"] * 0.7 or d == 0:
            continue
        if d > MAX_STUB:
            far.append((p["key"], net, round(d, 1)))
            continue
        if not _stub_ok(p, x, y, pads, segs):
            far.append((p["key"], net, f"补脚会短路 {d:.0f}"))
            continue
            continue
        layer = 1 if p.get("layer") in (1, 12, None) else p["layer"]
        stubs.append([net, layer, x, y, p["x"], p["y"], 10])
    return stubs, far


def synth_state(st, segs, vias):
    return {
        "components": st["components"],
        "tracks": [
            {"net": s[0], "layer": int(s[1]), "x1": s[2], "y1": s[3], "x2": s[4], "y2": s[5],
             "w": s[6] if len(s) > 6 else 10}
            for s in segs
        ],
        "vias": [{"net": v[0], "x": v[2], "y": v[3], "d": 24} for v in vias],
    }


def main() -> int:
    state_p, box_p, route_p = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    out_p = Path(sys.argv[4]) if len(sys.argv) > 4 else ROOT / "runs" / "pcb_route_v10.json"
    rounds = int(sys.argv[5]) if len(sys.argv) > 5 else 5

    st = json.loads(state_p.read_text(encoding="utf-8"))
    box = tuple(json.loads(box_p.read_text(encoding="utf-8"))["box"])
    rt = json.loads(route_p.read_text(encoding="utf-8"))
    segs = [list(s) for s in rt["segments"]]
    vias = [list(v) for v in rt["vias"]]
    pads = C.pads_of(st)

    best = None
    for rnd in range(rounds):
        stubs, far = compute_stubs(pads, segs, vias)
        cand_segs = segs + stubs
        res = C.analyze(synth_state(st, cand_segs, vias), 2.5)
        print(f"[轮{rnd}] 段 {len(cand_segs)} 过孔 {len(vias)} 补脚 {len(stubs)} "
              f"→ 未连通网 {res['disconnected_nets']} 岛 {res['islands']} 悬空 {res['total_floating']}")
        for net, groups in sorted(res["disconnected"].items()):
            print(f"        {net:8s} {len(groups)} 岛: " + " | ".join(",".join(g[:5]) for g in groups))

        if best is None or res["islands"] < best[0]:
            best = (res["islands"], list(cand_segs), [list(v) for v in vias], res)
        if not res["disconnected"] and not far:
            print("        ✓ 全板连通（离线判据）")
            break
        if far:
            for f in far[:6]:
                print("        远端:", f)

        need = set(res["disconnected"])
        for key, net, _d in far:
            if net:
                need.add(net)
        if not need:
            break
        sub = RP.route_subset(st, box, need, [tuple(s) for s in cand_segs], [])
        add = sub["segments"][len(cand_segs):]
        added_vias = [[v[0], 1, v[2], v[3]] for v in sub["vias"]]
        segs = cand_segs + [list(s) + [10] if len(s) == 6 else list(s) for s in add]
        vias = vias + added_vias
        print(f"        重布 {sorted(need)} → 新增段 {len(add)} 过孔 {len(added_vias)} 未布 {len(sub['failed'])}")

    islands, segs, vias, res = best
    out = {"segments": segs, "vias": vias, "offline": {"islands": islands,
           "disconnected": res["disconnected"], "floating": res["total_floating"]}}
    out_p.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"→ {out_p}  最优岛数 {islands} 段 {len(segs)} 过孔 {len(vias)}")
    return 0 if islands == 0 else 3


if __name__ == "__main__":
    raise SystemExit(main())
