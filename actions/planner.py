"""确定性 PCB 规划器：先摆位（移动/旋转），再沿 45° 折线布线。

设计依据（真实 PCB 工艺规范，不是原理图规范）：
1. PCB 走线用 0°/45°/90° 折线，段角度只在 {0,45,90,135}；相邻两段夹角不小于 90°，
   禁止锐角与回头折返（锐角在蚀刻时容易残留铜、且高频下阻抗突变）。
2. 布线前先调布局：器件按网络聚簇、横排、按焊盘跨度决定是否旋转 90°，
   让同网焊盘尽量对齐，缩短走线（这正是"先摆再走"的人工流程）。
3. 障碍 = 异网焊盘（按 clearance 膨胀）+ 已规划的其他网络路径；板框从真实 Outline 折线读取。
4. 同一输入 → 同一输出（邻接顺序、A* 优先队列均固定顺序）。
"""

from __future__ import annotations

import heapq
import itertools
import math
from typing import Any

from . import executor

OUTLINE_LAYER = 11
FALLBACK_BOUNDS = (900, 900, 4100, 3100)

# 8 个方向：4 正交 + 4 对角（对角就是 45°）
DIRS = [
    (1, 0), (1, 1), (0, 1), (-1, 1),
    (-1, 0), (-1, -1), (0, -1), (1, -1),
]


def _components(session_id: str) -> list[dict[str, Any]]:
    result = executor.execute_action("get_pcb_components", {}, session_id)
    comps: list[dict[str, Any]] = []
    for c in result.get("value", {}).get("items", []):
        pads = [
            {
                "padNumber": p.get("padNumber"),
                "x": float(p["x"]),
                "y": float(p["y"]),
                "net": (p.get("net") or "").strip(),
            }
            for p in (c.get("pads") or [])
        ]
        xs = [p["x"] for p in pads] or [float(c.get("x", 0))]
        ys = [p["y"] for p in pads] or [float(c.get("y", 0))]
        comps.append(
            {
                "designator": c.get("designator"),
                "x": float(c.get("x", 0)),
                "y": float(c.get("y", 0)),
                "rotation": float(c.get("rotation") or 0),
                "layer": int(c.get("layer") or 1),
                "pads": pads,
                "width": max(xs) - min(xs) or 60.0,
                "height": max(ys) - min(ys) or 30.0,
                "nets": {p["net"] for p in pads if p["net"]},
            }
        )
    return comps


def _outline_points(session_id: str) -> list[tuple[float, float]]:
    result = executor.execute_action("get_pcb_polylines", {}, session_id)
    pts: list[tuple[float, float]] = []
    for pl in result.get("value", {}).get("items", []):
        if pl.get("layer") != OUTLINE_LAYER:
            continue
        source = pl.get("source") or []
        if not source:
            continue
        if source[0] == "R" and len(source) >= 5:
            x, y, w, h = (float(v) for v in source[1:5])
            pts.extend([(x, y), (x + w, y), (x + w, y - h), (x, y - h)])
            continue
        i = 0
        if isinstance(source[0], (int, float)):
            pts.append((float(source[0]), float(source[1])))
            i = 2
        while i < len(source) - 2:
            if source[i] == "L":
                pts.append((float(source[i + 1]), float(source[i + 2])))
                i += 3
            else:
                i += 1
    return pts


def board_bounds(session_id: str, margin: int = 100) -> tuple[int, int, int, int]:
    """返回 (min_x, min_y, max_x, max_y)，已按 margin 内缩；无板框时退回默认值。"""
    pts = _outline_points(session_id)
    if len(pts) < 3:
        return FALLBACK_BOUNDS
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    min_x, max_x = int(min(xs)) + margin, int(max(xs)) - margin
    min_y, max_y = int(min(ys)) + margin, int(max(ys)) - margin
    if min_x >= max_x or min_y >= max_y:
        return FALLBACK_BOUNDS
    return (min_x, min_y, max_x, max_y)


# ------------------------------------------------------------------ 布局
def _clusters(comps: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """按共享网络做并查集分簇：同一簇里的器件通常是同一个功能块。"""
    parent = {c["designator"]: c["designator"] for c in comps}

    def find(k: str) -> str:
        while parent[k] != k:
            parent[k] = parent[parent[k]]
            k = parent[k]
        return k

    by_net: dict[str, list[str]] = {}
    for c in comps:
        for net in c["nets"]:
            by_net.setdefault(net, []).append(c["designator"])
    for members in by_net.values():
        for other in members[1:]:
            ra, rb = find(members[0]), find(other)
            if ra != rb:
                parent[rb] = ra

    groups: dict[str, list[dict[str, Any]]] = {}
    for c in comps:
        groups.setdefault(find(c["designator"]), []).append(c)
    out = list(groups.values())
    out.sort(key=lambda g: (-len(g), g[0]["designator"] or ""))
    for g in out:
        g.sort(key=lambda c: c["designator"] or "")
    return out


def _rot_offset(dx: float, dy: float, rot: float) -> tuple[float, float]:
    """把焊盘偏移按 rot 旋转。实测 V4.1.140（y 轴向下）：90° 为 (dx,dy)->(-dy,dx)。

    90/180/270 用整数公式（避免 cos(90°) 的 6e-17 误差）；其它角度（如乱放的 45°）
    走通用旋转矩阵，用于把任意角度的焊盘反推回 rot=0 基准。
    """
    r = int(rot) % 360
    if r == 90:
        return (-dy, dx)
    if r == 180:
        return (-dx, -dy)
    if r == 270:
        return (dy, -dx)
    if r == 0:
        return (dx, dy)
    a = math.radians(r)
    c, s = math.cos(a), math.sin(a)
    return (dx * c - dy * s, dx * s + dy * c)


def _norm_rotation(rot: float) -> int:
    return int(round(float(rot) / 90.0)) * 90 % 360


def _normalize_angles(session_id: str, comps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把斜放的器件先转正（只留 0/90/180/270），否则焊盘偏移没法当基准。"""
    steps: list[dict[str, Any]] = []
    for comp in comps:
        raw = float(comp["rotation"])
        if abs(raw - _norm_rotation(raw)) > 1:
            steps.append(
                {
                    "action": "move_component",
                    "arguments": {
                        "designator": comp["designator"],
                        "x": int(round(comp["x"])),
                        "y": int(round(comp["y"])),
                        "rotation": _norm_rotation(raw),
                    },
                }
            )
    return steps


def _base_pads(comp: dict[str, Any]) -> list[dict[str, Any]]:
    """把焊盘偏移反旋回 rot=0 的基准坐标（dx,dy 是相对器件中心的偏移）。

    用器件当前的**原始角度**反旋，而不是规整后的角度：否则一个斜放 45° 的器件会被
    当成 0° 处理，基准偏移全错，后续所有旋转评分都跟着错。
    """
    raw = float(comp["rotation"]) % 360
    out = []
    for p in comp["pads"]:
        dx, dy = p["x"] - comp["x"], p["y"] - comp["y"]
        bx, by = _rot_offset(dx, dy, (360 - raw) % 360)
        out.append({"padNumber": p["padNumber"], "net": p["net"], "dx": bx, "dy": by})
    return out


def _envelope(span_x: float, span_y: float, rot: int) -> tuple[float, float]:
    """旋转后的外框宽高（90/270 时宽高互换）。"""
    return (span_x, span_y) if rot % 180 == 0 else (span_y, span_x)


def _mst_len(points: list[tuple[float, float]]) -> float:
    """用 Prim 求一组焊盘的最小生成树长度（曼哈顿），近似该网络的走线总长。"""
    if len(points) < 2:
        return 0.0
    rest = list(points)
    used = [rest.pop(0)]
    total = 0.0
    while rest:
        best_d = None
        best_p = None
        for a in used:
            for b in rest:
                d = abs(a[0] - b[0]) + abs(a[1] - b[1])
                if best_d is None or d < best_d:
                    best_d, best_p = d, b
        total += best_d or 0.0
        used.append(best_p)
        rest.remove(best_p)
    return total


def _place_combo(
    group: list[dict[str, Any]],
    base: dict[str, list[dict[str, Any]]],
    rots: tuple[int, ...],
    bounds: tuple[int, int, int, int],
    spacing: float,
    grid: int,
) -> tuple[dict[str, dict[str, Any]], float]:
    """按给定旋转组合把一簇器件横排（放不下换行），返回坐标与评分。

    评分 = 簇内各网络焊盘 MST 长度之和（越小越省线）+ 越界罚 + 换行罚，
    这样 0/90/180/270 四个角度是"算出来"的，而不是拍脑袋定的。
    """
    min_x, min_y, max_x, max_y = bounds
    cursor_x = min_x + spacing / 2
    row_y = (min_y + max_y) / 2
    row_h = 60.0
    rows = 1
    placed: dict[str, dict[str, Any]] = {}

    for comp, rot in zip(group, rots):
        des = comp["designator"]
        pads0 = base[des]
        span_x = (max(p["dx"] for p in pads0) - min(p["dx"] for p in pads0)) or 40.0
        span_y = (max(p["dy"] for p in pads0) - min(p["dy"] for p in pads0)) or 20.0
        w, h = _envelope(span_x + 24, span_y + 24, rot)
        row_h = max(row_h, h)
        x = cursor_x + w / 2
        if x + w / 2 > max_x:
            rows += 1
            cursor_x = min_x + spacing / 2
            row_y += row_h + spacing
            row_h = h
            x = cursor_x + w / 2
        y = row_y
        if y + h / 2 > max_y:
            y = max_y - h / 2
        placed[des] = {
            "x": round(x / grid) * grid,
            "y": round(y / grid) * grid,
            "rot": rot,
            "layer": int(comp.get("layer") or 1),
        }
        cursor_x = x + w / 2 + spacing

    nets: dict[str, list[tuple[float, float]]] = {}
    score = 0.0
    for comp, rot in zip(group, rots):
        d = placed[comp["designator"]]
        for p in base[comp["designator"]]:
            ox, oy = _rot_offset(p["dx"], p["dy"], rot)
            px, py = d["x"] + ox, d["y"] + oy
            if px < min_x or px > max_x or py < min_y or py > max_y:
                over = max(min_x - px, px - max_x, 0) + max(min_y - py, py - max_y, 0)
                score += 100.0 * over
            if p["net"]:
                nets.setdefault(p["net"], []).append((px, py))
    score += sum(_mst_len(v) for v in nets.values())
    score += 500.0 * (rows - 1)
    return placed, score


def _greedy_rots(
    group: list[dict[str, Any]],
    base: dict[str, list[dict[str, Any]]],
    bounds: tuple[int, int, int, int],
    spacing: float,
    grid: int,
) -> tuple[int, ...]:
    """器件太多（>6）时退化成逐个贪心选角：每次取让当前簇评分最低的角度。"""
    chosen: list[int] = []
    for i in range(len(group)):
        best_rot, best_score = 0, float("inf")
        for rot in (0, 90, 180, 270):
            trial = tuple(chosen + [rot] + [0] * (len(group) - i - 1))
            _, sc = _place_combo(group[: i + 1], base, trial[: i + 1], bounds, spacing, grid)
            if sc < best_score - 1e-9:
                best_rot, best_score = rot, sc
        chosen.append(best_rot)
    return tuple(chosen)


def plan_layout(
    session_id: str,
    spacing: int = 300,
    margin: int = 100,
    grid: int = 25,
    max_enum: int = 6,
) -> list[dict[str, Any]]:
    """先摆位：按网络聚簇 → 横排 → 给每个器件选 0/90/180/270 中最省线的角度。

    选角不是拍脑袋：一簇内所有器件的角度组合被联合评估（4^n 枚举，n<=6），
    评分是簇内各网络焊盘 MST 长度之和 + 越界/换行罚，取全局最低。
    180° 的价值就在这里——极性器件（LED/二极管/电解）掉头后，目标焊盘能朝向来线方向。"""
    comps = _components(session_id)
    if not comps:
        return []

    steps: list[dict[str, Any]] = _normalize_angles(session_id, comps)
    base = {c["designator"]: _base_pads(c) for c in comps}
    bounds = board_bounds(session_id, margin=margin)

    for group in _clusters(comps):
        n = len(group)
        best_rots: tuple[int, ...] | None = None
        best_placed: dict[str, dict[str, Any]] | None = None
        best_score = float("inf")
        if n <= max_enum:
            for combo in itertools.product((0, 90, 180, 270), repeat=n):
                placed, sc = _place_combo(group, base, combo, bounds, spacing, grid)
                if sc < best_score - 1e-9:
                    best_rots, best_placed, best_score = combo, placed, sc
        else:
            best_rots = _greedy_rots(group, base, bounds, spacing, grid)
            best_placed, best_score = _place_combo(group, base, best_rots, bounds, spacing, grid)

        for comp in group:
            d = best_placed[comp["designator"]]
            args: dict[str, Any] = {
                "designator": comp["designator"],
                "x": int(d["x"]),
                "y": int(d["y"]),
                "rotation": int(d["rot"]),
            }
            if int(comp.get("layer") or 1) != 1:
                args["layer"] = int(comp.get("layer") or 1)
            steps.append({"action": "move_component", "arguments": args})
    return steps



# ------------------------------------------------------------------ 布线
def _block_cells(cells: list[tuple[float, float]], grid: int, radius: int) -> set[tuple[int, int]]:
    blocked: set[tuple[int, int]] = set()
    r = math.ceil(radius / grid)
    for ox, oy in cells:
        cx, cy = int(round(ox / grid)), int(round(oy / grid))
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if dx * dx + dy * dy <= r * r:
                    blocked.add((cx + dx, cy + dy))
    return blocked


def _angle_deg(dx: float, dy: float) -> float:
    return math.degrees(math.atan2(dy, dx)) % 180.0


def _legal_turn(d1: tuple[int, int], d2: tuple[int, int]) -> bool:
    """相邻两段夹角必须 ≥ 90°（禁止锐角回头）。"""
    dot = d1[0] * d2[0] + d1[1] * d2[1]
    return dot >= 0


def _smooth_45(path: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """把网格阶梯折线折成 45° 斜线：相邻的正交两段合并成一段对角。"""
    pts = list(path)
    changed = True
    while changed and len(pts) > 2:
        changed = False
        out = [pts[0]]
        i = 1
        while i < len(pts):
            if i + 1 < len(pts):
                d1 = (pts[i][0] - out[-1][0], pts[i][1] - out[-1][1])
                d2 = (pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                if abs(d1[0]) <= 1 and abs(d1[1]) <= 1 and abs(d2[0]) <= 1 and abs(d2[1]) <= 1:
                    if d1[0] * d2[0] == 0 and d1[1] * d2[1] == 0 and (d1[0] or d1[1]) and (d2[0] or d2[1]):
                        merged = (d1[0] + d2[0], d1[1] + d2[1])
                        target = (out[-1][0] + merged[0], out[-1][1] + merged[1])
                        if target == pts[i + 1]:
                            out.append(target)
                            i += 2
                            changed = True
                            continue
            out.append(pts[i])
            i += 1
        pts = out
    return pts


def _route_two_pads(
    a: dict[str, Any],
    b: dict[str, Any],
    obstacles: list[tuple[float, float]],
    extra_blocked: set[tuple[int, int]],
    grid: int,
    radius: int,
    bounds: tuple[int, int, int, int],
) -> list[tuple[int, int]] | None:
    """A* 在 8 邻域网格上找路，代价：正交 1、对角 √2；禁止锐角回头。"""
    min_x, min_y, max_x, max_y = bounds
    blocked = _block_cells(obstacles, grid, radius) | set(extra_blocked)

    start = (int(round(a["x"] / grid)), int(round(a["y"] / grid)))
    goal = (int(round(b["x"] / grid)), int(round(b["y"] / grid)))
    blocked.discard(start)
    blocked.discard(goal)

    def h(node: tuple[int, int]) -> float:
        dx, dy = abs(node[0] - goal[0]), abs(node[1] - goal[1])
        return max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)

    # 状态 = (格点, 来向索引)，用来禁止锐角回头
    start_state = (start, -1)
    best: dict[tuple[tuple[int, int], int], float] = {start_state: 0.0}
    parent: dict[tuple[tuple[int, int], int], tuple[tuple[int, int], int] | None] = {start_state: None}
    heap: list[tuple[float, int, tuple[tuple[int, int], int]]] = [(h(start), 0, start_state)]
    seq = 0
    goal_state: tuple[tuple[int, int], int] | None = None

    while heap:
        _, _, state = heapq.heappop(heap)
        cell, came = state
        if cell == goal:
            goal_state = state
            break
        for idx, (dx, dy) in enumerate(DIRS):
            nxt = (cell[0] + dx, cell[1] + dy)
            if nxt in blocked:
                continue
            px, py = nxt[0] * grid, nxt[1] * grid
            if px < min_x or px > max_x or py < min_y or py > max_y:
                continue
            if came >= 0 and not _legal_turn(DIRS[came], (dx, dy)):
                continue
            step = 1.0 if (dx == 0 or dy == 0) else math.sqrt(2)
            cost = best[state] + step
            ns = (nxt, idx)
            if cost < best.get(ns, float("inf")):
                best[ns] = cost
                parent[ns] = state
                seq += 1
                heapq.heappush(heap, (cost + h(nxt), seq, ns))

    if goal_state is None:
        return None
    cells: list[tuple[int, int]] = []
    node: tuple[tuple[int, int], int] | None = goal_state
    while node is not None:
        cells.append(node[0])
        node = parent[node]
    cells.reverse()
    cells = _smooth_45(cells)
    pts = [(cx * grid, cy * grid) for cx, cy in cells]
    # 端点吸附到焊盘真实坐标（不取整），保证走线真的搭在焊盘中心（否则会被判悬空）
    if pts:
        pts[0] = (round(float(a["x"]), 2), round(float(a["y"]), 2))
        pts[-1] = (round(float(b["x"]), 2), round(float(b["y"]), 2))
    dedup: list[tuple[int, int]] = []
    for p in pts:
        if not dedup or dedup[-1] != p:
            dedup.append(p)

    # 焊盘引出/引入必须走 0/90/45 度：吸附端点后如果变成非 45 度斜线，
    # 就在焊盘边上补一个正交拐点（人工布线也是从焊盘侧面垂直/水平引出再折 45°）。
    def _legal_stub(path: list[tuple[int, int]], at_start: bool) -> list[tuple[int, int]]:
        if len(path) < 2:
            return path
        if at_start:
            dx = path[1][0] - path[0][0]
            dy = path[1][1] - path[0][1]
            if dx and dy and abs(abs(dx) - abs(dy)) > 1:
                path.insert(1, (path[1][0], path[0][1]))
        else:
            dx = path[-1][0] - path[-2][0]
            dy = path[-1][1] - path[-2][1]
            if dx and dy and abs(abs(dx) - abs(dy)) > 1:
                path.insert(len(path) - 1, (path[-1][0], path[-2][1]))
        return path

    dedup = _legal_stub(dedup, True)
    dedup = _legal_stub(dedup, False)
    return dedup


def _via_point(
    a: dict[str, Any],
    b: dict[str, Any],
    bounds: tuple[int, int, int, int],
    dist: float = 100.0,
) -> tuple[int, int]:
    """给跨层连接挑过孔位置：焊盘沿"引出方向"外移一小段，再落孔。

    人工布线的习惯是先从焊盘侧边正交/45° 引出，在空地上打过孔换层，
    不把孔压在焊盘上（孔环与焊盘重叠会被 DRC 判间距不足）。
    """
    ax, ay = float(a["x"]), float(a["y"])
    bx, by = float(b["x"]), float(b["y"])
    dx, dy = bx - ax, by - ay
    if abs(dx) >= abs(dy):
        step = (dist if dx >= 0 else -dist, 0.0)
    else:
        step = (0.0, dist if dy >= 0 else -dist)
    min_x, min_y, max_x, max_y = bounds
    vx = min(max(ax + step[0], min_x + 60), max_x - 60)
    vy = min(max(ay + step[1], min_y + 60), max_y - 60)
    return (int(round(vx / 5) * 5), int(round(vy / 5) * 5))


def _nearest_chain(pads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    remain = list(pads)
    chain = [remain.pop(0)]
    while remain:
        last = chain[-1]
        nxt = min(remain, key=lambda p: abs(p["x"] - last["x"]) + abs(p["y"] - last["y"]))
        remain.remove(nxt)
        chain.append(nxt)
    return chain


def check_path_angles(points: list[tuple[int, int]]) -> dict[str, Any]:
    """校验 45° 规范：段角度 ∈ {0,45,90,135}，相邻段夹角 ≥ 90°。"""
    segs = []
    for i in range(len(points) - 1):
        dx = points[i + 1][0] - points[i][0]
        dy = points[i + 1][1] - points[i][1]
        if abs(dx) < 0.01 and abs(dy) < 0.01:
            continue
        ang = _angle_deg(dx, dy)
        segs.append({"angle": round(ang, 1), "d": (dx, dy)})
    bad_angles = [s for s in segs if min(abs(s["angle"] - t) for t in (0, 45, 90, 135)) > 1.0]
    bad_turns = []
    for i in range(len(segs) - 1):
        d1, d2 = segs[i]["d"], segs[i + 1]["d"]
        # 归一化到单位格向量再判夹角
        def unit(d):
            m = max(abs(d[0]), abs(d[1]))
            return (round(d[0] / m), round(d[1] / m))

        if not _legal_turn(unit(d1), unit(d2)):
            bad_turns.append(i)
    return {
        "segments": len(segs),
        "bad_angles": len(bad_angles),
        "bad_turns": len(bad_turns),
        "ok": not bad_angles and not bad_turns,
    }


def plan_routes(
    session_id: str,
    grid: int = 25,
    clearance_radius: int = 45,
    margin: int = 100,
) -> list[dict[str, Any]]:
    """按网表逐网走 45° 折线，避让异网焊盘与已规划的其他网络路径。"""
    comps = _components(session_id)
    pads = [
        {"designator": c["designator"], "layer": c.get("layer", 1), **p}
        for c in comps
        for p in c["pads"]
    ]
    nets: dict[str, list[dict[str, Any]]] = {}
    for p in pads:
        if p["net"]:
            nets.setdefault(p["net"], []).append(p)

    bounds = board_bounds(session_id, margin=margin)
    steps: list[dict[str, Any]] = []
    planned: set[tuple[int, int]] = set()

    for net in sorted(nets):
        group = nets[net]
        if len(group) < 2:
            continue
        obstacles = [(p["x"], p["y"]) for p in pads if p["net"] != net]
        chain = _nearest_chain(group)
        for i in range(len(chain) - 1):
            a, b = chain[i], chain[i + 1]
            la = int(a.get("layer") or 1)
            lb = int(b.get("layer") or 1)
            if la == lb:
                path = _route_two_pads(a, b, obstacles, planned, grid, clearance_radius, bounds)
                if not path:
                    continue
                steps.append(
                    {
                        "action": "route_path",
                        "arguments": {
                            "net": net,
                            "width": 10,
                            "layer": la,
                            "points": [list(p) for p in path],
                        },
                    }
                )
                planned |= _block_cells(path, grid, clearance_radius)
                continue

            # 跨层连接：焊盘层 → 引出到过孔 → 换层 → 目标焊盘层（SMD 焊盘只能在它所在层接出，
            # 所以换层必须靠过孔，这一点和人手工布线完全一致）。
            vp = _via_point(a, b, bounds)
            pa = {**a, "layer": la}
            pv_in = {"x": vp[0], "y": vp[1], "net": net, "padNumber": "VIA", "layer": la}
            pv_out = {"x": vp[0], "y": vp[1], "net": net, "padNumber": "VIA", "layer": lb}
            path1 = _route_two_pads(pa, pv_in, obstacles, planned, grid, clearance_radius, bounds)
            path2 = _route_two_pads(pv_out, {**b, "layer": lb}, obstacles, planned, grid, clearance_radius, bounds)
            if not path1 or not path2:
                continue
            steps.append(
                {
                    "action": "route_path",
                    "arguments": {"net": net, "width": 10, "layer": la, "points": [list(p) for p in path1]},
                }
            )
            steps.append(
                {
                    "action": "add_via",
                    "arguments": {
                        "net": net,
                        "x": vp[0],
                        "y": vp[1],
                        "holeDiameter": 12,
                        "diameter": 24,
                    },
                }
            )
            steps.append(
                {
                    "action": "route_path",
                    "arguments": {"net": net, "width": 10, "layer": lb, "points": [list(p) for p in path2]},
                }
            )
            planned |= _block_cells(path1, grid, clearance_radius)
            planned |= _block_cells(path2, grid, clearance_radius)
    return steps


def plan_all(session_id: str, grid: int = 25, clearance_radius: int = 45, margin: int = 100) -> list[dict[str, Any]]:
    """完整流程：先摆位（含旋转），再布线。"""
    return plan_layout(session_id, margin=margin, grid=grid) + plan_routes(
        session_id, grid=grid, clearance_radius=clearance_radius, margin=margin
    )
