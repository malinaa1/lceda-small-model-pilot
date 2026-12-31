import heapq
import json
import math
import time
from pathlib import Path

import numpy as np

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
obs = json.loads((ROOT / "runs" / "canvas_obs_for_incremental.json").read_text(encoding="utf-8"))
BOX = [210.0, 215.1, 3240.0, 1134.9]
CLEAR = 11.0
STEP = 10.0
GX0, GY0 = int(BOX[0] // STEP), int(math.ceil(BOX[1] / STEP))
GX1, GY1 = int(math.ceil(BOX[2] / STEP)), int(math.ceil(BOX[3] / STEP))
NX, NY = GX1 - GX0 + 1, GY1 - GY0 + 1
xs = (np.arange(NX) + GX0) * STEP
ys = (np.arange(NY) + GY0) * STEP
XX, YY = np.meshgrid(xs, ys, indexing="ij")
SLOTS = [(412.0, 801.0, 40.0, 16.0), (412.0, 549.0, 40.0, 16.0)]


def seg_dist(x1, y1, x2, y2, px, py):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2)) if L2 else 0.0
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def pad_half(p):
    a = math.radians(p["rot"])
    return (abs(p["w"] * math.cos(a)) + abs(p["h"] * math.sin(a))) / 2, (abs(p["w"] * math.sin(a)) + abs(p["h"] * math.cos(a))) / 2


def via_ok_precise(x, y, net):
    for ln in obs["lines"]:
        if ln["net"] == net:
            continue
        if min(ln["x1"], ln["x2"]) - 60 > x or max(ln["x1"], ln["x2"]) + 60 < x:
            continue
        if seg_dist(ln["x1"], ln["y1"], ln["x2"], ln["y2"], x, y) - ln["w"] / 2 < 12 + CLEAR + 2:
            return False
    for p in obs["pads"]:
        hx, hy = pad_half(p)
        ddx = max(0.0, abs(x - p["x"]) - hx)
        ddy = max(0.0, abs(y - p["y"]) - hy)
        d = math.hypot(ddx, ddy)
        if p["net"] != net and d < 12 + CLEAR + 2:
            return False
        if p.get("hole") and d < 42:
            return False
    for v in obs["vias"]:
        if math.hypot(v["x"] - x, v["y"] - y) < 32:
            return False
    for (sx, sy, hx, hy) in SLOTS:
        if abs(x - sx) < hx + 42 and abs(y - sy) < hy + 42:
            return False
    return True


def line_clear_exact(x1, y1, x2, y2, L, net, tw):
    n = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3.0) + 1)
    for k in range(n + 1):
        t = k / n
        px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        if px < BOX[0] + 14 or px > BOX[2] - 14 or py < BOX[1] + 14 or py > BOX[3] - 14:
            return False
        for (sx, sy, hx, hy) in SLOTS:
            if abs(px - sx) < hx + tw / 2 + 14 and abs(py - sy) < hy + tw / 2 + 14:
                return False
        for ln in obs["lines"]:
            if ln["net"] == net or ln["layer"] != L:
                continue
            if min(ln["x1"], ln["x2"]) - 50 > px or max(ln["x1"], ln["x2"]) + 50 < px or min(ln["y1"], ln["y2"]) - 50 > py or max(ln["y1"], ln["y2"]) + 50 < py:
                continue
            if seg_dist(ln["x1"], ln["y1"], ln["x2"], ln["y2"], px, py) - ln["w"] / 2 < tw / 2 + CLEAR:
                return False
        for v in obs["vias"]:
            if v["net"] == net or abs(v["x"] - px) > 80 or abs(v["y"] - py) > 80:
                continue
            if math.hypot(v["x"] - px, v["y"] - py) - v["d"] / 2 < tw / 2 + CLEAR:
                return False
        for p in obs["pads"]:
            if p["net"] == net or abs(p["x"] - px) > 120 or abs(p["y"] - py) > 120:
                continue
            if not p.get("hole") and p["layer"] not in (L, 12):
                continue
            hx, hy = pad_half(p)
            ddx = max(0.0, abs(px - p["x"]) - hx)
            ddy = max(0.0, abs(py - p["y"]) - hy)
            if math.hypot(ddx, ddy) < tw / 2 + CLEAR:
                return False
    return True


def bottom_grid(tw, net):
    margin = tw / 2 + CLEAR
    f = (XX >= BOX[0] + 16) & (XX <= BOX[2] - 16) & (YY >= BOX[1] + 16) & (YY <= BOX[3] - 16)
    L = 2
    for ln in obs["lines"]:
        if ln["net"] == net or ln["layer"] != L:
            continue
        x1, y1, x2, y2 = ln["x1"], ln["y1"], ln["x2"], ln["y2"]
        rad = ln["w"] / 2 + margin
        if max(x1, x2) + rad < xs[0] or min(x1, x2) - rad > xs[-1] or max(y1, y2) + rad < ys[0] or min(y1, y2) - rad > ys[-1]:
            continue
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        if L2 < 1e-6:
            d = np.hypot(XX - x1, YY - y1)
        else:
            t = np.clip(((XX - x1) * dx + (YY - y1) * dy) / L2, 0.0, 1.0)
            d = np.hypot(XX - (x1 + t * dx), YY - (y1 + t * dy))
        f &= (d > rad)
    for v in obs["vias"]:
        if v["net"] == net:
            continue
        rad = v["d"] / 2 + margin
        f &= ((XX - v["x"]) ** 2 + (YY - v["y"]) ** 2 > rad * rad)
    for p in obs["pads"]:
        if p["net"] == net:
            continue
        if not p.get("hole") and p["layer"] != 2:
            continue
        hx, hy = pad_half(p)
        f &= ~((np.abs(XX - p["x"]) <= hx + margin) & (np.abs(YY - p["y"]) <= hy + margin))
    for (sx, sy, hx, hy) in SLOTS:
        f &= ~((np.abs(XX - sx) <= hx + margin + 10) & (np.abs(YY - sy) <= hy + margin + 10))
    return f


def compress_chain(pts):
    if len(pts) <= 2:
        return pts
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        x0, y0 = out[-1]
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        cross = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
        if abs(cross) < 1e-2:
            continue
        out.append(pts[i])
    out.append(pts[-1])
    return out


def plan_bottom(net, tw, start_xy, start_via, exit_candidates):
    """start_via: (vx, vy) 固定起点过孔中心；若 None 则 start_xy 为插件焊盘直接底层接入"""
    free = bottom_grid(tw, net)
    exit_goal_map = {}
    for (ex, ey, tx, ty, gseg) in exit_candidates:
        if not line_clear_exact(ex, ey, tx, ty, 1, net, tw):
            continue
        if gseg is not None:
            sx1, sy1, sx2, sy2 = gseg[2], gseg[3], gseg[4], gseg[5]
            slen = math.hypot(sx2 - sx1, sy2 - sy1) or 1.0
            perp = abs((ex - sx1) * (sy2 - sy1) - (ey - sy1) * (sx2 - sx1)) / slen
            if perp < 3.0:
                continue
        wx, wy = round(ex, 2), round(ey, 2)
        # 若 wx,wy 本身有同网过孔则直接复用（通过过孔连顶层），否则要求该点可放过孔
        existing_via = any(v["net"] == net and math.hypot(v["x"] - wx, v["y"] - wy) < 15 for v in obs["vias"])
        if not existing_via and not via_ok_precise(wx, wy, net):
            continue
        exit_goal_map.setdefault((int(round(wx / STEP)), int(round(wy / STEP))), []).append((tx, ty, wx, wy))

    if not exit_goal_map:
        return None, "no valid exit entries"

    # 起点网格坐标
    sgx, sgy = int(round(start_xy[0] / STEP)), int(round(start_xy[1] / STEP))
    # 起点邻域找可起步的自由格（距 start_xy 或 start_via 最近）
    anchor = start_via if start_via else start_xy
    agx, agy = int(round(anchor[0] / STEP)), int(round(anchor[1] / STEP))
    s_keys = []
    for dx in range(-4, 5):
        for dy in range(-4, 5):
            gx, gy = agx + dx, agy + dy
            ii, jj = gx - GX0, gy - GY0
            if 0 <= ii < NX and 0 <= jj < NY and free[ii, jj]:
                d = math.hypot(gx * STEP - start_xy[0], gy * STEP - start_xy[1])
                s_keys.append((d, gx, gy))
    if not s_keys:
        return None, "no bottom start free cell near anchor"
    s_keys.sort()
    s_keys = s_keys[:6]

    h_keys = list(exit_goal_map.keys())

    def h(gx, gy):
        # 用最近 30 个出口粗估（加速）
        return min(math.hypot(gx - k[0], gy - k[1]) for k in h_keys[::max(1, len(h_keys) // 30)]) * 1.0

    pq = []
    best_g, parent = {}, {}
    for (d, gx, gy) in s_keys:
        k = (gx, gy)
        best_g[k] = 0.0
        parent[k] = None
        heapq.heappush(pq, (h(gx, gy), 0.0, k))
    dirs = [(1, 0, 10), (-1, 0, 10), (0, 1, 10), (0, -1, 10), (1, 1, 14.142), (1, -1, 14.142), (-1, 1, 14.142), (-1, -1, 14.142)]
    found = None
    exp = 0
    while pq and exp < 300000:
        _, g, k = heapq.heappop(pq)
        if g > best_g.get(k, 1e18) + 1e-6:
            continue
        exp += 1
        gx, gy = k
        if k in exit_goal_map and (gx, gy) not in [(sk[1], sk[2]) for sk in s_keys[:1]]:
            # 防止起终点过近退化，但允许
            found = k
            break
        for (dx, dy, c) in dirs:
            nx, ny = gx + dx, gy + dy
            ni, nj = nx - GX0, ny - GY0
            if not (0 <= ni < NX and 0 <= nj < NY and free[ni, nj]):
                continue
            if dx != 0 and dy != 0 and not (free[gx - GX0 + dx, gy - GY0] and free[gx - GX0, gy - GY0 + dy]):
                continue
            nk = (nx, ny)
            ng = g + c
            if ng < best_g.get(nk, 1e18) - 1e-6:
                best_g[nk] = ng
                parent[nk] = k
                heapq.heappush(pq, (ng + h(nx, ny), ng, nk))
    if not found:
        return None, f"bottom astar failed exp={exp}"

    chain = []
    cur = found
    while cur is not None:
        chain.append((cur[0] * STEP, cur[1] * STEP))
        cur = parent[cur]
    chain.reverse()
    poly = compress_chain(chain)

    ex_options = exit_goal_map[found]
    final_ex, final_ey, final_tx, final_ty = ex_options[0][2], ex_options[0][3], ex_options[0][0], ex_options[0][1]
    for (tx, ty, wx, wy) in ex_options:
        if line_clear_exact(wx, wy, tx, ty, 1, net, tw):
            final_ex, final_ey, final_tx, final_ty = wx, wy, tx, ty
            break

    # 组装底层物理折线：从底层起点精确坐标 (sx0, sy0) 开始
    sx0, sy0 = (start_via if start_via else start_xy)
    # 若 start_xy 与 start_via 不同（例如插件焊盘中心），底层第一段从 start_xy 焊盘中心出发最稳
    if not start_via:
        sx0, sy0 = start_xy
    full_poly = [(round(sx0, 2), round(sy0, 2))] + [p for p in poly if math.hypot(p[0] - sx0, p[1] - sy0) > 8.0]
    if math.hypot(full_poly[-1][0] - final_ex, full_poly[-1][1] - final_ey) > 0.5:
        full_poly.append((final_ex, final_ey))
    else:
        full_poly[-1] = (final_ex, final_ey)

    segs = []
    for i in range(len(full_poly) - 1):
        (x1, y1), (x2, y2) = full_poly[i], full_poly[i + 1]
        if math.hypot(x2 - x1, y2 - y1) < 0.5:
            continue
        segs.append([net, 2, round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2), tw])
    # 顶层出口接线（若出口点与目标点不同）
    if math.hypot(final_tx - final_ex, final_ty - final_ey) > 0.5:
        segs.append([net, 1, round(final_ex, 2), round(final_ey, 2), round(final_tx, 2), round(final_ty, 2), tw])

    new_vias = []
    if start_via is not None:
        new_vias.append([net, 1, round(start_via[0], 2), round(start_via[1], 2)])
    # 出口过孔：若出口点处没有同网过孔，且出口点不在目标焊盘/目标线可直接同层导通处（这里统一加出口过孔实现跨层）
    if math.hypot(final_tx - final_ex, final_ty - final_ey) > 0.5:
        existing_via = any(v["net"] == net and math.hypot(v["x"] - final_ex, v["y"] - final_ey) < 20 for v in obs["vias"])
        if not existing_via:
            new_vias.append([net, 1, round(final_ex, 2), round(final_ey, 2)])

    bad_segs = [s for s in segs if not line_clear_exact(s[2], s[3], s[4], s[5], s[1], net, tw)]
    for i in range(len(new_vias)):
        for j in range(i + 1, len(new_vias)):
            if math.hypot(new_vias[i][2] - new_vias[j][2], new_vias[i][3] - new_vias[j][3]) < 30:
                return None, "new vias too close"

    a45 = sum(1 for s in segs if abs(abs(s[4] - s[2]) - abs(s[5] - s[3])) < 0.2 or abs(s[4] - s[2]) < 0.05 or abs(s[5] - s[3]) < 0.05)
    info = f"exp={exp} badSeg={len(bad_segs)} angle45={a45}/{len(segs)} exit=({final_ex},{final_ey})->({final_tx},{final_ty})"
    return {"segments": segs, "vias": new_vias, "badSegs": bad_segs}, info


# 预占固定起点过孔（贴片断连焊盘中心）：
# U1_5 (854,780.6) VBAT、U1_7 (754,780.6) CHRG
for net, vx, vy in [("VBAT", 854.0, 780.6), ("CHRG", 754.0, 780.6)]:
    obs["vias"].append({"net": net, "x": vx, "y": vy, "d": 24.0, "reserved": True})


def top_goal_candidates(net, near_x, near_y):
    lst = []
    for ln in obs["lines"]:
        if ln["net"] != net or ln["layer"] != 1:
            continue
        for (tx, ty) in [(ln["x1"], ln["y1"]), (ln["x2"], ln["y2"])]:
            d = math.hypot(tx - near_x, ty - near_y)
            for r in (25.0, 35.0, 45.0):
                for ang in range(0, 360, 45):
                    ex = round((tx + r * math.cos(math.radians(ang))) / 10.0) * 10.0
                    ey = round((ty + r * math.sin(math.radians(ang))) / 10.0) * 10.0
                    seg = [ln["net"], ln["layer"], ln["x1"], ln["y1"], ln["x2"], ln["y2"], ln["w"]]
                    lst.append((d, ex, ey, tx, ty, seg))
    lst.sort(key=lambda x: x[0])
    seen, out = set(), []
    for item in lst:
        k = (item[1], item[2], item[3], item[4])
        if k in seen:
            continue
        seen.add(k)
        out.append((item[1], item[2], item[3], item[4], item[5]))
        if len(out) >= 260:
            break
    return out


u15 = [p for p in obs["pads"] if p["label"] == "U1_5"][0]
u17 = [p for p in obs["pads"] if p["label"] == "U1_7"][0]
s11 = [p for p in obs["pads"] if p["label"] == "S1_1"][0]
d32 = [p for p in obs["pads"] if p["label"] == "D3_2"][0]

# 三组任务：CHRG 最先规划（因为它跨 2100mil 长走廊），然后两条 VBAT
chrg_exits = []
for ang in range(0, 360, 30):
    for r in (30.0, 45.0, 60.0):
        ex = round((d32["x"] + r * math.cos(math.radians(ang))) / 10.0) * 10.0
        ey = round((d32["y"] + r * math.sin(math.radians(ang))) / 10.0) * 10.0
        chrg_exits.append((ex, ey, d32["x"], d32["y"], None))

tasks = [
    ("CHRG", 12.0, (u17["x"], u17["y"]), (754.0, 780.6), chrg_exits),
    ("VBAT", 16.0, (u15["x"], u15["y"]), (854.0, 780.6), top_goal_candidates("VBAT", u15["x"], u15["y"])),
    ("VBAT", 16.0, (s11["x"], s11["y"]), None, top_goal_candidates("VBAT", s11["x"], s11["y"])),
]

out = {"segments": [], "vias": []}
for (net, w, sxy, svia, exs) in tasks:
    t0 = time.time()
    res, info = plan_bottom(net, w, sxy, svia, exs)
    print(f"TASK {net} start={sxy}: {info} ({time.time()-t0:.1f}s)")
    if res:
        print("  segs:", len(res["segments"]), "vias:", res["vias"])
        if res["badSegs"]:
            print("  BAD SEGS:", res["badSegs"])
        for s in res["segments"]:
            print("    seg:", s)
        out["segments"].extend(res["segments"])
        out["vias"].extend(res["vias"])
        for s in res["segments"]:
            obs["lines"].append({"net": s[0], "layer": s[1], "x1": s[2], "y1": s[3], "x2": s[4], "y2": s[5], "w": s[6]})
        for v in res["vias"]:
            obs["vias"].append({"net": v[0], "x": v[2], "y": v[3], "d": 24.0})

(ROOT / "runs" / "bottom_bridge_patch.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("SAVED bottom bridge:", len(out["segments"]), "segs,", len(out["vias"]), "vias")
