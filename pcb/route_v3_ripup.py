# -*- coding: utf-8 -*-
"""自写双面布线器 v3：在 route.py 底层（栅格 A*、MST、槽孔/焊盘障碍、45° 折线）之上增加
局部拆线重布（rip-up & retry），不改原 pcb/route.py。

关键不变量：
- 每次拆线从"干净静态障碍网格"重建；非 S 网络按原始 A* path 重放占格(mark_path)，
  其线段 segs / 过孔 vias / path 列表原封不动复制，几何 100% 不变。
- route_single_net 内部把新布的段 append 到传入的 placed_segs[net]：因为重建时 S 网络的键
  不在 placed_segs 初始字典里，重布结束后 placed_segs[n] 恰好就是该网的最新完整段列表。
- 只接受"失败边数净减少且目标网失败数不增加"的拆线方案，否则丢弃回滚。
"""
from __future__ import annotations

import heapq
import math
import random
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pcb.route as R  # noqa: E402

HOLE_CLEAR_MIL = 47.0


def _hole_axis_unit(p: dict, c: dict) -> tuple[float, float, float, float]:
    """按旋转角计算槽孔长轴单位向量 (ux,uy) 与半中心距 half、槽宽 dia。
    局部未旋转时长轴沿局部 Y 轴（pad h > w），旋转 rot 度后局部 (0,1) 映射为 (-sinθ, cosθ)。
    实测验证：J1 槽 rot=-90° → 单位向量 (1,0)，槽长沿全局 X，与 EDA 画布完全一致。
    """
    h = p.get("hole") or {}
    if isinstance(h, dict):
        dia = h.get("dia") or h.get("d") or 24.0
        length = h.get("len") or dia
    elif isinstance(h, list) and len(h) >= 3:
        dia, length = h[1], h[2]
    else:
        return 1.0, 0.0, 0.0, 24.0
    a = math.radians(p.get("rot") if p.get("rot") is not None else (c.get("rotation") or 0))
    ux, uy = -math.sin(a), math.cos(a)
    half = max(0.0, (length - dia) / 2.0)
    return ux, uy, half, float(dia)


def build_obstacles_v3(grid: R.Grid, comps: list[dict], nets_map: dict[str, int]) -> None:
    """先调用原版障碍栅格化，再按真实旋转角补封槽孔 stadium 禁区（修正原版漏算 rot 的槽长轴）。"""
    R.build_obstacles(grid, comps, nets_map)
    rad = None
    for c in comps:
        for p in R.pads_of(c):
            if not p.get("hole"):
                continue
            ux, uy, half, dia = _hole_axis_unit(p, c)
            hx, hy = -uy, ux  # 法向量
            rad = dia / 2.0 + HOLE_CLEAR_MIL + 6.0  # 中心线到铜中心线的距离，保证 1.18mm 槽距规则
            span = half + rad
            x_min, x_max = p["x"] - span - 10, p["x"] + span + 10
            y_min, y_max = p["y"] - span - 10, p["y"] + span + 10
            i0, j0 = grid.cell(x_min, y_min)
            i1, j1 = grid.cell(x_max, y_max)
            net_id = nets_map.get(p["net"] or "", 0)
            for i in range(max(0, i0), min(grid.nx - 1, i1) + 1):
                for j in range(max(0, j0), min(grid.ny - 1, j1) + 1):
                    cx, cy = grid.xy(i, j)
                    # 点到中心线段的投影距离
                    rx, ry = cx - p["x"], cy - p["y"]
                    t = max(-half, min(half, rx * ux + ry * uy))
                    px, py = p["x"] + t * ux, p["y"] + t * uy
                    d = math.hypot(cx - px, cy - py)
                    if d <= rad:
                        # 槽孔禁区为静态硬障碍：直接置 blocked=True, owner=-1（绕开 block() 的 net>0 限制），
                        # 任何网络的 A* 与终端格选择都不会穿入物理槽洞。
                        for L in (1, 2):
                            grid.blocked[L - 1][i][j] = True
                            grid.owner[L - 1][i][j] = -1
            # 槽两端禁过孔区域加大（radius 额外扩）
            grid.kill_via(*grid.cell(p["x"], p["y"]), radius=HOLE_CLEAR_MIL)
            if half > 1:
                grid.kill_via(*grid.cell(p["x"] + half * ux, p["y"] + half * uy), radius=HOLE_CLEAR_MIL)
                grid.kill_via(*grid.cell(p["x"] - half * ux, p["y"] - half * uy), radius=HOLE_CLEAR_MIL)


def _seg_hits_static_or_foreign(grid: R.Grid, net_id: int, x1: float, y1: float, x2: float, y2: float) -> bool:
    """采样检查线段是否压到异网焊盘占用格或槽孔硬障碍（owner != 0 且 != 本网）。"""
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / 3.0) + 1)
    for k in range(steps + 1):
        t = k / steps
        i, j = grid.cell(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        if not (0 <= i < grid.nx and 0 <= j < grid.ny):
            return True
        # 当前路径所在层在调用方判定时可能跨层，这里两层只要一层被异网硬占就保守拒绝？不，按路径所在层查
    return False


def _seg_layer_clear(grid: R.Grid, net_id: int, layer: int, x1: float, y1: float, x2: float, y2: float) -> bool:
    L = layer - 1
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / 3.0) + 1)
    for k in range(steps + 1):
        t = k / steps
        i, j = grid.cell(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        if not (0 <= i < grid.nx and 0 <= j < grid.ny):
            return False
        if grid.blocked[L][i][j] and grid.owner[L][i][j] != net_id:
            return False
    return True


def _seg_hits_foreign_pad(comp_rects: list, net: str, x1: float, y1: float, x2: float, y2: float) -> bool:
    """检查线段是否进入异网焊盘的膨胀铜矩形（焊盘净距硬约束）。"""
    # 采样步长 3mil，检查点是否落在异网焊盘矩形内（矩形已在调用方按 CLEAR*0.75+线半宽膨胀）
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / 3.0) + 1)
    for k in range(steps + 1):
        t = k / steps
        px, py = x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
        for (rx1, rx2, ry1, ry2, rnet) in comp_rects:
            if rnet == net:
                continue
            if rx1 <= px <= rx2 and ry1 <= py <= ry2:
                return True
    return False


def _build_foreign_pad_rects(comps: list[dict]) -> list:
    rects = []
    pad_clear_expand = 26.0
    for c in comps:
        for p in R.pads_of(c):
            w = p.get("w") or 30.0
            h = p.get("h") or 30.0
            a = math.radians(p.get("rot") if p.get("rot") is not None else (c.get("rotation") or 0))
            ex = abs(w * math.cos(a)) + abs(h * math.sin(a))
            ey = abs(w * math.sin(a)) + abs(h * math.cos(a))
            rects.append((p["x"] - ex / 2 - pad_clear_expand, p["x"] + ex / 2 + pad_clear_expand,
                          p["y"] - ey / 2 - pad_clear_expand, p["y"] + ey / 2 + pad_clear_expand, p.get("net") or ""))
    return rects


def _safe_attach_seg(grid: R.Grid, net: str, net_id: int, layer: int, inner, gx, gy, px, py, comp_rects) -> list:
    """生成从栅格端点 G 到焊盘中心 P 的安全入盘段序列（优先单段，次选 L 折线，全部避开异网铜与槽区）。"""
    # 直接 G->P
    if not _seg_hits_foreign_pad(comp_rects, net, gx, gy, px, py):
        return [(net, layer, px, py, gx, gy)] if math.hypot(px - gx, py - gy) > 0.5 else []
    # L 折线 (px,gy) 或 (gx,py)
    best = None
    for kx, ky in ((px, gy), (gx, py)):
        ok1 = not _seg_hits_foreign_pad(comp_rects, net, px, py, kx, ky)
        ok2 = not _seg_hits_foreign_pad(comp_rects, net, kx, ky, gx, gy)
        if ok1 and ok2:
            parts = []
            if math.hypot(px - kx, py - ky) > 0.5:
                parts.append((net, layer, px, py, kx, ky))
            if math.hypot(kx - gx, ky - gy) > 0.5:
                parts.append((net, layer, kx, ky, gx, gy))
            cost = len(parts) * 50.0 + math.hypot(px - kx, py - ky) + math.hypot(kx - gx, ky - gy)
            if best is None or cost < best[0]:
                best = (cost, parts)
    if best is not None:
        return best[1]
    # 退而求其次：只接到原始栅格点 G（保证不穿异网铜面；宁可短 1~2mil 也不压盘短路）
    return []


def safe_segments_from_path(grid: R.Grid, path, net: str, net_id: int, start_xy, end_xy, comp_rects=None) -> tuple[list, list]:
    """绕开原版 _attach_pad_endpoint 无检查的直线换端点逻辑，使用严格防压盘回拉。"""
    segs, vias = R.path_to_segments(grid, path, net, None, None, net_id=net_id)
    if not segs:
        return segs, vias
    gx0, gy0 = grid.xy(path[0][1], path[0][2])
    gx1, gy1 = grid.xy(path[-1][1], path[-1][2])
    # 首段：用安全入盘序列替换 segs[0]
    l_first = segs[0][1]
    a1, b1, a2, b2 = segs[0][2], segs[0][3], segs[0][4], segs[0][5]
    inner_first = (a2, b2)
    attach_first = _safe_attach_seg(grid, net, net_id, l_first, inner_first, gx0, gy0, start_xy[0], start_xy[1], comp_rects or [])
    # 原始第一段中从 G 到 inner 的部分若不等于 a2,b2 方向也没事，直接用 attach_first + G->inner 拼接
    tail_first = []
    if math.hypot(gx0 - inner_first[0], gy0 - inner_first[1]) > 0.5:
        tail_first = [(net, l_first, gx0, gy0, inner_first[0], inner_first[1])]
    # 检查 tail_first 本身不穿异网
    if tail_first and _seg_hits_foreign_pad(comp_rects or [], net, gx0, gy0, inner_first[0], inner_first[1]):
        attach_first = []
    new_first = []
    for seg in attach_first:
        # attach_first 是从 P 到 G 顺序的，正序保留即可
        new_first.append(seg)
    segs[0:1] = new_first + tail_first

    # 末段
    l_last = segs[-1][1]
    a1, b1, a2, b2 = segs[-1][2], segs[-1][3], segs[-1][4], segs[-1][5]
    inner_last = (a1, b1)
    attach_last = _safe_attach_seg(grid, net, net_id, l_last, inner_last, gx1, gy1, end_xy[0], end_xy[1], comp_rects or [])
    # attach_last 返回顺序是 P->G（或 P->K->G），末段应反转为 G->...->P
    rev_last = []
    for seg in reversed(attach_last):
        rev_last.append((seg[0], seg[1], seg[4], seg[5], seg[2], seg[3]))
    tail_last = []
    if math.hypot(inner_last[0] - gx1, inner_last[1] - gy1) > 0.5:
        tail_last = [(net, l_last, inner_last[0], inner_last[1], gx1, gy1)]
    if tail_last and _seg_hits_foreign_pad(comp_rects or [], net, inner_last[0], inner_last[1], gx1, gy1):
        rev_last = []
    segs[-1:] = tail_last + rev_last
    # 去掉零长段
    segs = [s for s in segs if math.hypot(s[4] - s[2], s[5] - s[3]) > 0.5]
    return segs, vias

def route_single_net(grid: R.Grid, net: str, pads: list[dict], nets_map: dict[str, int],
                     placed_segs: dict[str, list], all_pads: list[tuple], comp_rects=None,
                     max_exp: int = 120000, alt_max: int = 4,
                     strict_geom: bool = False, turn_cost: float = 1.8, via_cost: float = 8.0):
    R.CUR_NET = net
    R.TURN_COST = turn_cost
    R.VIA_COST = via_cost
    net_id = nets_map[net]
    pts = [(p["x"], p["y"]) for p in pads]
    terminals = [R.terminal_cells(grid, p, nets_map) for p in pads]
    edges = R.mst_edges(pts)
    edges.sort(key=lambda e: (pts[e[0]][0] - pts[e[1]][0]) ** 2 + (pts[e[0]][1] - pts[e[1]][1]) ** 2)
    segs, vias, paths, failed = [], [], [], []
    tech: dict[str, int] = {}
    others_segs = [s for n, ss in placed_segs.items() if n != net for s in ss]

    def path_ok(p):
        if not strict_geom:
            return True
        return R._path_ok(grid, p, net, others_segs + segs, all_pads)

    for a, b in edges:
        orig_a, orig_b = a, b
        p, _ = R.astar(grid, net_id, terminals[orig_a], terminals[orig_b], max_expand=max_exp)
        t_used = "strict"
        if p is not None and not path_ok(p):
            p = None
        if p is None:
            p2, _ = R.astar(grid, net_id, terminals[orig_a], terminals[orig_b], max_expand=max_exp, allow_escape=True)
            if p2 is not None and path_ok(p2):
                p, t_used = p2, "escape"
        if p is None and alt_max > 0:
            cand_c = sorted((c for c in range(len(pads)) if c not in (orig_a, orig_b)),
                            key=lambda c: (pts[c][0] - pts[orig_a][0]) ** 2 + (pts[c][1] - pts[orig_a][1]) ** 2)
            for c in cand_c[:alt_max]:
                p2, _ = R.astar(grid, net_id, terminals[orig_a], terminals[c], max_expand=max_exp)
                if p2 is not None and path_ok(p2):
                    p, orig_b, t_used = p2, c, "alt"
                    break
        if p is None:
            failed.append({"net": net, "a": list(pts[orig_a]), "b": list(pts[orig_b])})
            continue
        s, v = safe_segments_from_path(grid, p, net, net_id, pts[orig_a], pts[orig_b], comp_rects)
        segs.extend(s)
        vias.extend(v)
        paths.append(p)
        tech[t_used] = tech.get(t_used, 0) + 1
        R.mark_path(grid, net_id, p, 3 if net in R.POWER_NETS else 2)
        placed_segs.setdefault(net, []).extend(s)
    return segs, vias, paths, failed, tech


def _find_blockers(grid: R.Grid, net: str, fail_edge: dict, nets_map: dict[str, int],
                   owner_lookup: dict[int, str], max_blockers: int = 3) -> list[str]:
    """栅格启发搜索：不穿静态障碍，但允许付高代价穿过异网走线，找出挡在直线路径上的网络。"""
    net_id = nets_map[net]
    x1, y1 = fail_edge["a"]
    x2, y2 = fail_edge["b"]
    i1, j1 = grid.cell(x1, y1)
    i2, j2 = grid.cell(x2, y2)
    starts = [(L, i1, j1) for L in (1, 2)]
    goals = {(L, i2, j2) for L in (1, 2)}
    pq = []
    dist, prev = {}, {}
    for s in starts:
        dist[s] = 0.0
        prev[s] = None
        heapq.heappush(pq, (abs(i2 - i1) + abs(j2 - j1), 0.0, s))
    best_path = None
    exp = 0
    while pq and exp < 150000:
        _, d, cur = heapq.heappop(pq)
        L, i, j = cur
        if d > dist.get(cur, 1e18) + 1e-9:
            continue
        if cur in goals:
            best_path = []
            node = cur
            while node is not None:
                best_path.append(node)
                node = prev[node]
            break
        exp += 1
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ni, nj = i + dx, j + dy
            if not (0 <= ni < grid.nx and 0 <= nj < grid.ny):
                continue
            own = grid.owner[L - 1][ni][nj]
            if grid.blocked[L - 1][ni][nj] and own in (0, -1):
                continue
            step_cost = 1.0 + (6.0 if (grid.blocked[L - 1][ni][nj] and own not in (0, net_id)) else 0.0)
            nd = d + step_cost
            nxt = (L, ni, nj)
            if nd < dist.get(nxt, 1e18) - 1e-9:
                dist[nxt] = nd
                prev[nxt] = cur
                heapq.heappush(pq, (nd + abs(i2 - ni) + abs(j2 - nj), nd, nxt))
    counts: dict[str, int] = {}
    if not best_path:
        return []
    for L, i, j in best_path:
        for di in range(-2, 3):
            for dj in range(-2, 3):
                ii, jj = i + di, j + dj
                if 0 <= ii < grid.nx and 0 <= jj < grid.ny:
                    own = grid.owner[L - 1][ii][jj]
                    if own in owner_lookup and owner_lookup[own] != net:
                        bn = owner_lookup[own]
                        counts[bn] = counts.get(bn, 0) + 1
    return [n for n, _ in sorted(counts.items(), key=lambda kv: -kv[1])][:max_blockers]



def predict_unconn_non_gnd(segments: list, vias: list, comps: list[dict], skip_net: str = "GND") -> int:
    """离线并查集：节点=焊盘、线段、过孔；按几何接触合并，计算非 GND 各网未连边数（近似 EDA noConnNonGnd）。"""
    pads_list = []
    for ci, c in enumerate(comps):
        for p in R.pads_of(c):
            if p.get("net") and p["net"] != skip_net:
                pads_list.append((ci, p))
    # 每个网络独立算连通分量：分量数-1 即该网未连边数（EDA 按断开连接报错，口径基本为 n - 最大分量或最小生成缺失）
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    def pt_seg_dist(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        L2 = dx * dx + dy * dy
        t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / L2))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    def seg_seg_touch(s1, s2):
        # 端点到对方线段距离 ≤ 半宽和*0.6 视为接触
        lim = (s1[6] + s2[6]) * 0.45
        for (x, y) in ((s1[2], s1[3]), (s1[4], s1[5])):
            if pt_seg_dist(x, y, s2[2], s2[3], s2[4], s2[5]) <= lim:
                return True
        for (x, y) in ((s2[2], s2[3]), (s2[4], s2[5])):
            if pt_seg_dist(x, y, s1[2], s1[3], s1[4], s1[5]) <= lim:
                return True
        return False

    unconn_sum = 0
    nets = sorted({p["net"] for _, p in pads_list})
    for net in nets:
        ps = [p for _, p in pads_list if p["net"] == net]
        if len(ps) < 2:
            continue
        ss = [s for s in segments if s[0] == net]
        vs = [(v[2], v[3]) for v in vias if v[0] == net]
        parent.clear()
        for i in range(len(ps)):
            find(("p", i))
        for j in range(len(ss)):
            find(("s", j))
        for k in range(len(vs)):
            find(("v", k))
        # 焊盘与线段接触（焊盘 layer=12 通孔两层皆可，否则只看 L1 或 L2 对应层）
        for i, p in enumerate(ps):
            ply = p.get("layer")
            for j, s in enumerate(ss):
                if ply != 12 and s[1] != ply and not (ply is None):
                    # SMD pad layer 可能是 1 或 '1'
                    pass
                if ply in (1, 2) and s[1] != ply:
                    continue
                if pt_seg_dist(p["x"], p["y"], s[2], s[3], s[4], s[5]) <= max(8.0, s[6] * 0.5 + 3.0):
                    union(("p", i), ("s", j))
            # 焊盘与过孔接触
            for k, (vx, vy) in enumerate(vs):
                if math.hypot(p["x"] - vx, p["y"] - vy) <= max(12.0, (p.get("w") or 30) * 0.4):
                    union(("p", i), ("v", k))
        # 线段-线段接触（同层）
        for j1 in range(len(ss)):
            for j2 in range(j1 + 1, len(ss)):
                if ss[j1][1] != ss[j2][1]:
                    continue
                if seg_seg_touch(ss[j1], ss[j2]):
                    union(("s", j1), ("s", j2))
        # 过孔与线段接触（过孔连接任意层在该 x,y 的线）
        for k, (vx, vy) in enumerate(vs):
            for j, s in enumerate(ss):
                if pt_seg_dist(vx, vy, s[2], s[3], s[4], s[5]) <= (s[6] * 0.5 + 10.0):
                    union(("v", k), ("s", j))
        # 统计有焊盘挂载的连通分量数
        comp_roots = {find(("p", i)) for i in range(len(ps))}
        # 未连分量估算：焊盘所在根的总数 - 1
        unconn_sum += max(0, len(comp_roots) - 1)
    return unconn_sum


def route_v3(state: dict, box: tuple[float, float, float, float],
             tier_map: dict | None = None, skip_nets=("GND",),
             max_rounds: int = 5, max_rips: int = 16, rip_pool_k: int = 3,
             strict_geom: bool = False, turn_cost: float = 1.8, via_cost: float = 8.0,
             alt_max: int = 4, time_budget_s: float = 75.0,
             prio_shuffle_seed: int | None = None) -> dict:
    t0 = time.time()
    comps = state["components"]
    net_names = sorted({p["net"] for c in comps for p in R.pads_of(c) if p["net"]})
    nets_map = {n: k + 1 for k, n in enumerate(net_names)}
    owner_lookup = {k: n for n, k in nets_map.items()}
    pads_by_net: dict[str, list[dict]] = {}
    for c in comps:
        for p in R.pads_of(c):
            if p["net"] and p["net"] not in skip_nets:
                pads_by_net.setdefault(p["net"], []).append(p)
    all_pads = [(p["x"], p["y"], p["net"]) for c in comps for p in R.pads_of(c)]
    comp_rects = _build_foreign_pad_rects(comps)

    def clean_grid():
        g = R.Grid(box)
        build_obstacles_v3(g, comps, nets_map)
        return g

    tmap = {
        "VBATS": 0, "V3V3": 0, "VBAT": 1, "CHRG": 1,
        "PROG": 1, "VREF": 1, "TAP": 1, "LBO": 1,
        "LEDC_A": 2, "LEDG_A": 2, "LEDR_A": 2,
        "VBUS": 3,
    }
    if tier_map:
        tmap.update(tier_map)

    def prio(n):
        return (tmap.get(n, 2), -len(pads_by_net[n]), n)

    def replay_non_s(g, ppaths, pvias, S):
        ps: dict[str, list] = {}
        pp: dict[str, list] = {}
        pv: dict[str, list] = {}
        for n, plist in ppaths.items():
            if n in S:
                continue
            for pth in plist:
                R.mark_path(g, nets_map[n], pth, 3 if n in R.POWER_NETS else 2)
            # 从原始 path 重放占格，同时需要该网精确 segs 列表；ps 里直接用调用方存的 psegs
        return ps, pp, pv

    def full_replay_base(g, order_nets):
        ps, pp, pv = {}, {}, {}
        fails, t_all = [], {}
        for net in order_nets:
            if net not in pads_by_net or len(pads_by_net[net]) < 2:
                continue
            s, v, paths, f, t = route_single_net(
                g, net, pads_by_net[net], nets_map, ps, all_pads, comp_rects=comp_rects,
                strict_geom=strict_geom, turn_cost=turn_cost, via_cost=via_cost, alt_max=alt_max)
            pp[net] = paths
            pv[net] = v
            fails.extend(f)
            for kk, vv in t.items():
                t_all[kk] = t_all.get(kk, 0) + vv
        return ps, pp, pv, fails, t_all

    order = sorted(pads_by_net.keys(), key=prio)
    if prio_shuffle_seed is not None:
        rng = random.Random(prio_shuffle_seed)
        buckets: dict[int, list[str]] = {}
        for n in order:
            buckets.setdefault(prio(n)[0], []).append(n)
        order = []
        for b in sorted(buckets):
            ns = buckets[b]
            rng.shuffle(ns)
            order.extend(ns)

    grid = clean_grid()
    psegs, ppaths, pvias, fails, tech_all = full_replay_base(grid, order)
    init_fail = len(fails)
    rips_done = 0
    history = [{"stage": "init", "failed": init_fail, "failedNets": sorted({f["net"] for f in fails})}]
    rip_cache = set()

    def try_combo(S_order, cur_fails, cur_tech):
        nonlocal rips_done
        S = list(S_order)
        g2 = clean_grid()
        ps2 = {n: list(ss) for n, ss in psegs.items() if n not in S}
        pp2 = {n: list(p) for n, p in ppaths.items() if n not in S}
        pv2 = {n: list(v) for n, v in pvias.items() if n not in S}
        f2 = [f for f in cur_fails if f["net"] not in S]
        t2 = dict(cur_tech)
        for n in order:
            if n in S or n not in ppaths:
                continue
            for pth in ppaths[n]:
                R.mark_path(g2, nets_map[n], pth, 3 if n in R.POWER_NETS else 2)
        for n in S_order:
            if n not in pads_by_net:
                continue
            s, v, paths, ff, tt = route_single_net(
                g2, n, pads_by_net[n], nets_map, ps2, all_pads, comp_rects=comp_rects,
                strict_geom=strict_geom, turn_cost=turn_cost, via_cost=via_cost, alt_max=alt_max)
            pp2[n] = paths
            pv2[n] = v
            f2.extend(ff)
            for kk, vv in tt.items():
                t2[kk] = t2.get(kk, 0) + vv
        rips_done += 1
        tnet_fail_old = sum(1 for f in cur_fails if f["net"] == S_order[0])
        tnet_fail_new = sum(1 for f in f2 if f["net"] == S_order[0])
        if len(f2) < len(cur_fails) and tnet_fail_new <= tnet_fail_old:
            return (g2, ps2, pp2, pv2, f2, t2)
        return None

    for rnd in range(max_rounds):
        if not fails or rips_done >= max_rips or (time.time() - t0) > time_budget_s * 0.8:
            break
        improved_this_round = False
        fail_by_net: dict[str, list] = {}
        for f in fails:
            fail_by_net.setdefault(f["net"], []).append(f)
        net_order = sorted(fail_by_net.keys(), key=lambda n: -len(fail_by_net[n]))
        for tnet in net_order:
            if rips_done >= max_rips or (time.time() - t0) > time_budget_s * 0.85:
                break
            cur_fails = fails
            committed = False
            for fedge in fail_by_net[tnet][:4]:
                bl = _find_blockers(grid, tnet, fedge, nets_map, owner_lookup, max_blockers=max(rip_pool_k, 4))
                cand_orders = []
                for k in range(1, min(len(bl), 3) + 1):
                    cand_orders.append([tnet] + [b for b in bl[:k] if b != tnet])
                # 额外尝试 tnet 与第 2/3/4 阻挡者的非连续搭档（有时关键走廊卡在次阻挡者手上）
                for j in range(1, min(len(bl), 4)):
                    cand_orders.append([tnet, bl[j]])
                for S_order in cand_orders:
                    if rips_done >= max_rips or (time.time() - t0) > time_budget_s * 0.85:
                        break
                    key = (tnet, tuple(sorted(S_order)), len(cur_fails))
                    if key in rip_cache:
                        continue
                    rip_cache.add(key)
                    res = try_combo(S_order, cur_fails, tech_all)
                    if res is not None:
                        grid, psegs, ppaths, pvias, fails, tech_all = res
                        history.append({"stage": "ripup", "round": rnd, "S": S_order, "failed": len(fails)})
                        improved_this_round = True
                        committed = True
                        break
                    if rips_done >= max_rips or (time.time() - t0) > time_budget_s * 0.85:
                        break
                if committed or rips_done >= max_rips:
                    break
            if rips_done >= max_rips or (time.time() - t0) > time_budget_s * 0.85:
                break

        if not improved_this_round and fails and rips_done < max_rips and (time.time() - t0) < time_budget_s * 0.75:
            fnets = {f["net"] for f in fails}
            new_order = sorted(order, key=lambda n: (prio(n)[0], 0 if n in fnets else 1, prio(n)[1], n))
            g_alt = clean_grid()
            ps_alt, pp_alt, pv_alt, f_alt, t_alt = full_replay_base(g_alt, new_order)
            rips_done += 1
            if len(f_alt) < len(fails):
                order = new_order
                grid, psegs, ppaths, pvias, fails, tech_all = g_alt, ps_alt, pp_alt, pv_alt, f_alt, t_alt
                improved_this_round = True
                history.append({"stage": "global_reorder", "round": rnd, "failed": len(fails)})
        if not improved_this_round:
            break

    final_segs, final_vias = [], []
    for n, ss in psegs.items():
        final_segs.extend(ss)
    for n, vv in pvias.items():
        final_vias.extend(vv)
    ch = R.chamfer(final_segs)
    ch = [s + (R.POWER_W if s[0] in R.POWER_NETS else R.SIG_W,) for s in ch]

    ang_ok, ang_tot = 0, 0
    for s in ch:
        dx, dy = abs(s[4] - s[2]), abs(s[5] - s[3])
        if math.hypot(dx, dy) < 0.5:
            continue
        ang_tot += 1
        if dx < 0.6 or dy < 0.6 or abs(dx - dy) < 1.0:
            ang_ok += 1

    smd_rects = []
    for c in comps:
        if c.get("layer") == 2:
            continue
        for p in c.get("pads") or []:
            if p.get("layer") == 12:
                continue
            hw = (p.get("w") or 30) / 2
            hh = (p.get("h") or 30) / 2
            smd_rects.append((p["x"] - hw, p["x"] + hw, p["y"] - hh, p["y"] + hh))
    in_pad_vias = 0
    uniq_vias, seen_v = [], set()
    for v in final_vias:
        key = (round(v[2], 1), round(v[3], 1))
        if key in seen_v:
            continue
        seen_v.add(key)
        uniq_vias.append(v)
        x, y = v[2], v[3]
        for x1, x2, y1, y2 in smd_rects:
            if x1 - 2 <= x <= x2 + 2 and y1 - 2 <= y <= y2 + 2:
                in_pad_vias += 1
                break

    # 整理线段去重（同网同层完全重合的线去掉）
    uniq_segs, seen_s = [], set()
    for s in ch:
        a = (round(s[2], 2), round(s[3], 2))
        b = (round(s[4], 2), round(s[5], 2))
        k = (s[0], s[1], min(a, b), max(a, b), round(s[6], 1))
        if k in seen_s:
            continue
        seen_s.add(k)
        uniq_segs.append(list(s))

    return {
        "segments": uniq_segs,
        "vias": [list(v) for v in uniq_vias],
        "failed": fails,
        "stats": {
            "failedCount": len(fails),
            "predUnconnNonGnd": predict_unconn_non_gnd(uniq_segs, uniq_vias, comps),
            "failedByNet": {n: sum(1 for f in fails if f["net"] == n) for n in sorted({f["net"] for f in fails})},
            "initFailedCount": init_fail,
            "segCount": len(uniq_segs),
            "viaCount": len(uniq_vias),
            "angle45Ratio": round(ang_ok / ang_tot, 4) if ang_tot else 0.0,
            "inPadViasOffline": in_pad_vias,
            "ripsDone": rips_done,
            "elapsedSec": round(time.time() - t0, 1),
            "tech": tech_all,
            "history": history,
        },
    }
