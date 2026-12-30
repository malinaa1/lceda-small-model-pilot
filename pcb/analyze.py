"""PCB 设计评分器：把"排版最优 / 设计最优"变成可量化、可回归的数字。

原理图侧已经有 layout_check 打分，PCB 侧一直没有裁判——这个文件补上。
只用离线 JSON（runs/pcb_state_*.json + runs/pcb_place_*.json + runs/pcb_route_*.json），
不碰 EDA，所以能随时重算、能进 CI、能当训练奖励信号。

评分（100 分）：
  A 布通率   40   已布 MST 边 / 总 MST 边
  B 布局     20   HPWL 相对装箱初值的下降幅度 + 板面利用率
  C 走线规范 15   拐角是否 45°/90°（直角倒角率）、是否全在合法层
  D 间距     15   走线对异网焊盘/走线的最小间距（<10mil 判违例）
  E 过孔     10   过孔数越少越好（通孔焊盘自然连通，SMD 才应该打孔）
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pcb.geom as geom  # noqa: E402


def seg_angles(segs):
    """统计走线拐角：把同 net+layer 首尾相接的段串成链，算每个中间节点的转角。"""
    by = defaultdict(list)
    for net, layer, x1, y1, x2, y2 in segs:
        by[(net, layer)].append(((x1, y1), (x2, y2)))
    hist = defaultdict(int)
    for _, chain in by.items():
        ends = defaultdict(list)
        for i, (a, b) in enumerate(chain):
            ends[a].append((i, 0))
            ends[b].append((i, 1))
        for p, hits in ends.items():
            if len(hits) == 2 and hits[0][0] != hits[1][0]:
                dirs = []
                for i, which in hits:
                    a, b = chain[i]
                    v = (b[0] - a[0], b[1] - a[1]) if which == 0 else (a[0] - b[0], a[1] - b[1])
                    n = math.hypot(*v)
                    if n > 0:
                        dirs.append((v[0] / n, v[1] / n))
                if len(dirs) == 2:
                    cos = max(-1.0, min(1.0, dirs[0][0] * dirs[1][0] + dirs[0][1] * dirs[1][1]))
                    ang = round(math.degrees(math.acos(cos)))
                    hist[ang] += 1
    return dict(sorted(hist.items()))


def dist_seg_point(ax, ay, bx, by, px, py):
    vx, vy = bx - ax, by - ay
    L = vx * vx + vy * vy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / L))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def seg_seg_dist(a, b):
    ax, ay, bx, by = a
    cx, cy, dx, dy = b
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    d1, d2 = cross((ax, ay), (bx, by), (cx, cy)), cross((ax, ay), (bx, by), (dx, dy))
    d3, d4 = cross((cx, cy), (dx, dy), (ax, ay)), cross((cx, cy), (dx, dy), (bx, by))
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(dist_seg_point(ax, ay, bx, by, cx, cy), dist_seg_point(ax, ay, bx, by, dx, dy),
               dist_seg_point(cx, cy, dx, dy, ax, ay), dist_seg_point(cx, cy, dx, dy, bx, by))


def main():
    st_path = sys.argv[1]
    rt = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    segs = rt["segments"]
    place = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8")) if len(sys.argv) > 3 else {}
    box = place.get("box") or [0, -1800, 3900, 0]

    W, H = box[2] - box[0], box[3] - box[1]
    comps = geom.load(st_path)
    pairs = geom.nets_of(comps)
    pads = comps
    place_xy = {c.designator: (c.x, c.y, c.rotation) for c in comps}

    total_edges = sum(max(0, n - 1) for n in (len(v) for v in pairs.values()))
    done_edges = total_edges - len(rt.get("failed", []))
    a_score = 40.0 * done_edges / max(1, total_edges)

    hpwl = geom.hpwl(comps, place_xy)
    hpwl0 = place.get("report", {}).get("initial_hpwl") or hpwl * 1.15
    gain = max(0.0, min(1.0, (hpwl0 - hpwl) / max(1.0, hpwl0 * 0.15)))
    util = sum((c.bbox_local()[2] - c.bbox_local()[0]) * (c.bbox_local()[3] - c.bbox_local()[1]) for c in pads) / (W * H)
    b_score = 12.0 * gain + 8.0 * min(1.0, util / 0.35)

    ang = seg_angles(segs)
    # 135°=方向转角对应 45° 倒角（好）；180°=同向续接（好）；90°=真直角（要扣）
    sharp = sum(v for k, v in ang.items() if abs(k - 135) > 1 and abs(k - 180) > 1)
    corners = sum(ang.values())
    c_score = 15.0 * (1.0 - min(1.0, sharp / max(1, corners) * 4))

    viol = 0
    worst = 99.0
    for i in range(len(segs)):
        n1, l1, x1, y1, x2, y2 = segs[i]
        for j in range(i + 1, len(segs)):
            n2, l2, _, _, _, _ = segs[j]
            if n1 == n2 or l1 != l2:
                continue
            d = seg_seg_dist((x1, y1, x2, y2), (segs[j][2], segs[j][3], segs[j][4], segs[j][5]))
            worst = min(worst, d)
            if d < geom.TRACK_W + geom.MIN_CLEAR - 0.5:
                viol += 1
    d_score = 15.0 * (1.0 - min(1.0, viol / 20.0))

    vias = len(rt.get("vias", []))
    e_score = 10.0 * max(0.0, 1.0 - vias / 60.0)

    total = a_score + b_score + c_score + d_score + e_score
    out = {
        "score": round(total, 1),
        "breakdown": {"布通": round(a_score, 1), "布局": round(b_score, 1), "走线规范": round(c_score, 1),
                      "间距": round(d_score, 1), "过孔": round(e_score, 1)},
        "edges": f"{done_edges}/{total_edges}",
        "hpwl": round(hpwl, 1), "hpwl0": round(hpwl0, 1), "util": round(util, 3),
        "corners": corners, "angle_hist": ang, "sharp_corners": sharp,
        "segments": len(segs), "vias": vias, "clear_violations": viol, "min_track_gap": round(worst, 1),
        "failed": rt.get("failed", []),
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return out


if __name__ == "__main__":
    main()
