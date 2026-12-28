"""确定性 PCB 布线规划器：在网格上避让异网焊盘，生成正交走线。"""

from __future__ import annotations

import math
from collections import deque
from typing import Any

from . import executor


def _pads(session_id: str) -> list[dict[str, Any]]:
    result = executor.execute_action("get_pcb_components", {}, session_id)
    pads: list[dict[str, Any]] = []
    for c in result.get("value", {}).get("items", []):
        for p in c.get("pads") or []:
            pads.append(
                {
                    "designator": c.get("designator"),
                    "padNumber": p.get("padNumber"),
                    "x": int(round(float(p["x"]))),
                    "y": int(round(float(p["y"]))),
                    "net": p.get("net") or "",
                }
            )
    return pads


def _simplify(path: list[tuple[int, int]]) -> list[tuple[int, int]]:
    if len(path) <= 2:
        return path
    out = [path[0]]
    for i in range(1, len(path) - 1):
        x0, y0 = out[-1]
        x1, y1 = path[i]
        x2, y2 = path[i + 1]
        d1 = (x1 - x0, y1 - y0)
        d2 = (x2 - x1, y2 - y1)
        if d1 == d2:
            continue
        out.append(path[i])
    out.append(path[-1])
    return out


def _route_two_pads(
    a: dict[str, Any],
    b: dict[str, Any],
    obstacles: list[tuple[int, int]],
    grid: int,
    radius: int,
    bounds: tuple[int, int, int, int],
) -> list[tuple[int, int]] | None:
    min_x, min_y, max_x, max_y = bounds
    blocked = set()
    r_cells = math.ceil(radius / grid)
    for ox, oy in obstacles:
        for dx in range(-r_cells, r_cells + 1):
            for dy in range(-r_cells, r_cells + 1):
                if dx * dx + dy * dy <= r_cells * r_cells:
                    blocked.add((ox // grid + dx, oy // grid + dy))

    start = (a["x"] // grid, a["y"] // grid)
    goal = (b["x"] // grid, b["y"] // grid)
    if start in blocked:
        blocked.discard(start)
    if goal in blocked:
        blocked.discard(goal)

    dirs = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    queue = deque([start])
    parent = {start: None}
    while queue:
        cur = queue.popleft()
        if cur == goal:
            break
        cx, cy = cur
        for dx, dy in dirs:
            nx, ny = cx + dx, cy + dy
            if (nx, ny) in parent or (nx, ny) in blocked:
                continue
            px, py = nx * grid, ny * grid
            if px < min_x or px > max_x or py < min_y or py > max_y:
                continue
            parent[(nx, ny)] = cur
            queue.append((nx, ny))

    if goal not in parent:
        return None
    path = []
    node = goal
    while node is not None:
        path.append((node[0] * grid, node[1] * grid))
        node = parent[node]
    path.reverse()
    return _simplify(path)


def plan_routes(
    session_id: str,
    grid: int = 25,
    clearance_radius: int = 45,
) -> list[dict[str, Any]]:
    """返回一组 route_path 动作步骤，避开异网焊盘。"""
    pads = _pads(session_id)
    nets: dict[str, list[dict[str, Any]]] = {}
    for p in pads:
        if p["net"]:
            nets.setdefault(p["net"], []).append(p)

    bounds = (900, 900, 4100, 3100)
    steps: list[dict[str, Any]] = []
    for net, group in nets.items():
        if len(group) < 2:
            continue
        obstacles = [(p["x"], p["y"]) for p in pads if p["net"] != net]
        path = None
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                path = _route_two_pads(group[i], group[j], obstacles, grid, clearance_radius, bounds)
                if path:
                    break
            if path:
                break
        if path:
            steps.append(
                {
                    "action": "route_path",
                    "arguments": {"net": net, "width": 10, "layer": 1, "points": [list(p) for p in path]},
                }
            )
    return steps
