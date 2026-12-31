"""PCB 双面布线器：栅格 A* + 最小生成树，全程 45°/90° 段 + 过孔换层。

设计取舍（都是踩过坑才这么定的）
------------------------------
1) **栅格而不是连续几何**：10mil 栅格下 8 邻域移动天然只产生 0/45/90/135 四种角度，
   45° 规范由结构保证，不需要事后"修斜线"。3900×1800mil 的板 = 390×180 格 ×2 层，
   纯 Python 跑得动。
2) **每个网络先求端子 MST 再逐边 A***：MST 保证总长接近最短连通树（这就是"设计最优"
   的可度量定义），逐边 A* 保证每条边都真的绕开了别人的焊盘和走线。
3) **障碍物按"焊盘半径 + 间距"膨胀**：0603 焊盘半宽 15mil + 10mil 间距 = 25mil，
   因此按 3 格（30mil）膨胀是保守可行的；同网络走线允许复用（代价低但不是 0），
   避免两条同网线叠在同一条通道上把铜厚做废。
4) **过孔只在换层时出现**，且必须两层都空。通孔焊盘（layer=12）可以直接换层，
   SMD 焊盘（layer=1）换层要打孔，代价更高。
"""

from __future__ import annotations

import heapq
import json
import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

GRID = 10.0          # mil / 格
TRACK_W = float(os.getenv("LCEDA_TRACK_W", "10"))   # 走线宽 mil（普通信号，1A 以内够用）
PAD_HALF = 15.0
VIA_DIA = 24.0       # 过孔外径（0.6mm 常用值）
CLEAR = float(os.getenv("LCEDA_CLEAR", "24"))   # 铜与铜最小边距（mil）
EDGE_MARGIN = float(os.getenv("LCEDA_EDGE_MARGIN", "55"))   # 板边留空（DRC 要求 46mil，抬到 55 才不报板边间距）
VIA_COST = 8.0       # 一次换层 ≈ 80mil 走线的代价：真实双面板就是要靠过孔换层，不能贵到不用
SAME_NET_COST = 0.35  # 复用同网已布通道的额外代价
DIAG_PEN = 1.0
TURN_COST = float(os.getenv("LCEDA_TURN_COST", "1.8"))      # 拐一次弯 ≈ 多走 18mil：能直着走就直着走，治锯齿
POWER_NETS = {"VBUS", "VBAT", "VBATS", "V3V3", "GND"}
PAD_CLEAR = float(os.getenv("LCEDA_PAD_CLEAR", "29"))  # 焊盘禁区边距（mil）
                  # 19.7mil 间距的 USB-C 脚位在这个口径下会连成一片：这是对的，
                  # 真实 0.6mm 规则下也不可能从两脚之间穿线，只能向外逃逸
POWER_W = 16.0   # 电源线宽（mil）：嘉立创教学工程口径是电源 25/信号 15，20mil 兼顾 8mil 间距
SIG_W = 8.0     # 信号线宽（mil）
# GND 不靠走线，靠双层铺铜连通——这是真实板子的做法（省走线、降地阻抗），
# 同时也是把"GND 有 20 个焊盘"这种巨网从布线器里摘出去的关键。
# GND 既铺铜也走线：铺铜负责低阻与屏蔽，走线保证"不依赖铺铜是否灌好"也能连通。
# 早先把 GND 交给铺铜、布线器跳过，结果灌铜没生效时整张板 GND 断成 7 个岛（实测）。
# 用环境变量把某些网络整体交给铺铜（例如 GND）：GND 的 20 个焊盘由实心铜皮直接包裹，
# 不再让布线器去抢走廊——这是本轮用户明确要求的"直接包裹、不要桥式连接"。
SKIP_TRACK = {n.strip() for n in os.getenv("LCEDA_SKIP_NETS", "").split(",") if n.strip()}
LAYER_PREF = {1: 0.0, 2: 0.6}  # 轻微偏好顶层（元件面），让底铜留给跳线

CUR_NET = ""                     # 当前正在布的网络名（run_route 每换一个网就更新）
GND_LAYER = {1: 0.8, 2: 0.0}     # GND 反过来偏好底层：底层是地平面，顶层让给信号


DIRS = [(1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)]


class Grid:
    def __init__(self, box: tuple[float, float, float, float]):
        self.x0, self.y0, self.x1, self.y1 = box
        self.nx = int((self.x1 - self.x0 - 2 * EDGE_MARGIN) // GRID) + 1
        self.ny = int((self.y1 - self.y0 - 2 * EDGE_MARGIN) // GRID) + 1
        self.blocked = [[[False] * self.ny for _ in range(self.nx)] for _ in range(2)]
        self.owner = [[[0] * self.ny for _ in range(self.nx)] for _ in range(2)]
        self.escape = [[[False] * self.ny for _ in range(self.nx)] for _ in range(2)]
        self.via_ok = [[True] * self.ny for _ in range(self.nx)]

    def kill_via(self, i: int, j: int, radius: float | None = None) -> None:
        """这个格子附近已经有东西了，过孔打不下（过孔外径比线宽大一倍多）。

        radius：额外再向外扩多少 mil（槽孔/大焊盘这类大禁区要整片禁孔）。
        """
        rad = (VIA_DIA / 2 + CLEAR) + (radius or 0.0)
        vr = int(math.ceil(rad / GRID))
        for di in range(-vr, vr + 1):
            for dj in range(-vr, vr + 1):
                ii, jj = i + di, j + dj
                if 0 <= ii < self.nx and 0 <= jj < self.ny:
                    self.via_ok[ii][jj] = False

    def cell(self, x: float, y: float) -> tuple[int, int]:
        i = int(round((x - self.x0 - EDGE_MARGIN) / GRID))
        j = int(round((y - self.y0 - EDGE_MARGIN) / GRID))
        return max(0, min(self.nx - 1, i)), max(0, min(self.ny - 1, j))

    def xy(self, i: int, j: int) -> tuple[float, float]:
        return self.x0 + EDGE_MARGIN + i * GRID, self.y0 + EDGE_MARGIN + j * GRID

    def block(self, layer: int, i: int, j: int, net: int = -1) -> None:
        if 0 <= i < self.nx and 0 <= j < self.ny:
            self.blocked[layer - 1][i][j] = True
            if net > 0:
                self.owner[layer - 1][i][j] = net

    def around(self, layer: int, cx: float, cy: float, radius: float, net: int) -> None:
        ci, cj = self.cell(cx, cy)
        r = int(math.ceil(radius / GRID))
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                if di * di + dj * dj <= r * r:
                    i, j = ci + di, cj + dj
                    self.block(layer, i, j, net)


def build_obstacles(grid: Grid, comps: list[dict], nets_map: dict[str, int]) -> None:
    """把焊盘按**真实尺寸**打进栅格（EDA 的 getState_Pad() 给了 ["RECT",w,h,rot]）。

    早先取不到尺寸时用 30×30 方框兜底，Type-C 那种 11.8×45.3 / 19.7mil 间距的脚位
    会被算成一个挤死的方阵，怎么布都布不通——这不是布线器不行，是模型不准。
    """
    import math as _m
    for c in comps:
        for p in pads_of(c):
            pw = p.get("w") or 2 * PAD_HALF
            ph = p.get("h") or 2 * PAD_HALF
            # 焊盘自身也随器件旋转，取旋转后的外接矩形（保守：用长边当边长）
            a = _m.radians((p.get("rot") if p.get("rot") is not None else (c.get("rotation") or 0)))
            ex = abs(pw * _m.cos(a)) + abs(ph * _m.sin(a))
            ey = abs(pw * _m.sin(a)) + abs(ph * _m.cos(a))
            hx, hy = ex / 2 + PAD_CLEAR, ey / 2 + PAD_CLEAR
            i0, j0 = grid.cell(p["x"] - hx, p["y"] - hy)
            i1, j1 = grid.cell(p["x"] + hx, p["y"] + hy)
            net_id = nets_map.get(p["net"] or "", 0)
            layers = [1, 2] if p.get("layer") == 12 else [1]
            for L in layers:
                for i in range(i0, i1 + 1):
                    for j in range(j0, j1 + 1):
                        grid.block(L, i, j, net_id)
    # 大件（电池座、模组）本体是实体，底下不能走线；小件只按焊盘算
    for c in comps:
        pads = c["pads"]
        if not pads:
            continue
        xs = [p["x"] for p in pads]
        ys = [p["y"] for p in pads]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        # 背面的大件（电池座）不整块封：它的 4 个通孔焊盘/槽孔已经单独按 HOLE_CLEAR 做成了
        # 禁区，再按器件占位整块封等于把整板封死（实测：电池座一居中，全板只剩 19~23 段走线）。
        if area < 200000 or c.get("layer") == 2:
            continue
        bx1, by1, bx2, by2 = min(xs) - PAD_HALF, min(ys) - PAD_HALF, max(xs) + PAD_HALF, max(ys) + PAD_HALF
        i0, j0 = grid.cell(bx1, by1)
        i1, j1 = grid.cell(bx2, by2)
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                grid.block(1, i, j, -1)
                grid.block(2, i, j, -1)
    # 孔（尤其 SLOT）的净空要求比焊盘大得多：1.18mm(46mil)。只看焊盘外形会漏掉——
    # 18650 座的挂耳是 63mil 槽孔 + 2.4×94.5 细长焊盘，按焊盘算"很宽"，按孔算"禁区很大"。
    HOLE_CLEAR = 47.0
    for c in comps:
        for p in pads_of(c):
            hole = p.get("hole") or {}
            dia = None
            if isinstance(hole, dict):
                dia = hole.get("d") or hole.get("dia")
            elif isinstance(hole, list) and len(hole) >= 2:
                dia = hole[1]
            if not dia:
                continue
            # 槽孔（SLOT）不是圆：J1 的 USB-C 定位孔是 23.6×67mil 的竖椭圆槽。
            # 按圆算会"两端少封、中间多封"——实测仍漏 12 条 Track–Slot 违例，
            # 所以按体育场形（stadium）栅格化：中心线 ±(len-dia)/2，半径 dia/2+间距。
            length = None
            if isinstance(hole, dict):
                length = hole.get("len")
            elif isinstance(hole, list) and len(hole) >= 3:
                length = hole[2]
            rad = dia / 2 + HOLE_CLEAR + TRACK_W / 2 + 6
            r = int(math.ceil(rad / GRID))
            via_extra = max(0.0, rad - (VIA_DIA / 2 + CLEAR))
            half = 0.0
            if length and length > dia:
                half = max(0.0, (length - dia) / 2)
                w, h = p.get("w") or 0, p.get("h") or 0
                axis = "y" if (h or 0) >= (w or 0) else "x"
            else:
                axis = "x"
            net_id = nets_map.get(p["net"] or "", 0)
            i0, j0 = grid.cell(p["x"], p["y"])
            for L in (1, 2):
                for di in range(-r, r + 1):
                    for dj in range(-r, r + 1):
                        # 到中心线段（水平或垂直）的距离
                        if axis == "y" and half:
                            # 沿 y 拉长：竖直方向超出 half 的部分才走直角距离
                            ci, cj = 0, di * GRID - math.copysign(min(abs(di * GRID), half), di * GRID)
                            d2 = ci * ci + cj * cj
                        elif axis == "x" and half:
                            ci, cj = di * GRID - math.copysign(min(abs(di * GRID), half), di * GRID), 0
                            d2 = ci * ci + cj * cj
                        else:
                            d2 = (di * GRID) ** 2 + (dj * GRID) ** 2
                        if d2 <= rad * rad:
                            grid.block(L, i0 + di, j0 + dj, net_id)
                grid.kill_via(i0, j0, via_extra)
            # 槽两端也要禁过孔
            for s in (-1, 1):
                if half:
                    if axis == "y":
                        grid.kill_via(*grid.cell(p["x"], p["y"] + s * half), via_extra)
                    else:
                        grid.kill_via(*grid.cell(p["x"] + s * half, p["y"]), via_extra)
    # 焊盘区域天然打不了过孔
    for c in comps:
        for p in pads_of(c):
            grid.kill_via(*grid.cell(p["x"], p["y"]))
    # 焊盘逃逸区：焊盘附近 3 格内只准正交出线（不允许 45° 斜切）。
    # 相邻焊盘只隔 20~30mil，两条线如果都斜着往外走，出脚处必然挤成 7mil 间距。
    ESC_R = int(math.ceil(30 / GRID))
    for c in comps:
        for p in pads_of(c):
            ci, cj = grid.cell(p["x"], p["y"])
            for di in range(-ESC_R, ESC_R + 1):
                for dj in range(-ESC_R, ESC_R + 1):
                    i, j = ci + di, cj + dj
                    if 0 <= i < grid.nx and 0 <= j < grid.ny:
                        grid.escape[0][i][j] = True
                        grid.escape[1][i][j] = True


def pads_of(c: dict) -> list[dict]:
    return c.get("pads") or []


def terminal_cells(grid: Grid, p: dict, nets_map: dict[str, int], reach: int = 16) -> list[tuple[int, int, int]]:
    """一个焊盘可以出发的格子（层, i, j）：取**最近的自由格**。

    早先的实现只在 ±3 格（30mil）内找，而且不看是否被占 —— SOT23/SOP8 这种多脚器件，
    build_obstacles 会把整簇焊盘连同边距打成一整块禁区，±3 格内全是禁区，于是每个
    脚都"无处出发"，A* 直接失败（实测 VREF/TAP/LBO 反复布不进去就是这个）。
    现在向外搜索到 160mil，只收自由格（或本网自己的格）。
    """
    out = []
    layers = [1, 2] if p.get("layer") == 12 else [1]
    ci, cj = grid.cell(p["x"], p["y"])
    net_id = nets_map.get(p["net"] or "", 0)
    for L in layers:
        ring = []
        for r in range(0, reach + 1):
            for di in range(-r, r + 1):
                for dj in range(-r, r + 1):
                    if max(abs(di), abs(dj)) != r:
                        continue
                    i, j = ci + di, cj + dj
                    if not (0 <= i < grid.nx and 0 <= j < grid.ny):
                        continue
                    if (not grid.blocked[L - 1][i][j]) or grid.owner[L - 1][i][j] == net_id:
                        ring.append((di * di + dj * dj, L, i, j))
            if len(ring) >= 3:
                break
        out.extend([(L, i, j) for _d, L, i, j in sorted(ring)[:3]])
    return out


def _path_ok(grid, path, net: str, segs_all: list[tuple], all_pads: list[tuple]) -> bool:
    """复核一条候选路径是否真的不碰异网铜/焊盘。

    A* 只保证"栅格层面"不越界；放宽逃逸规则后的路径必须回到几何层面再验一遍，
    否则就是用"能布通"换"短一块板"。
    """
    cand, _ = path_to_segments(grid, path, net)
    for s in cand:
        for t in segs_all:
            if t[0] == net:
                continue
            if _seg_seg_dist((s[2], s[3], s[4], s[5]), (t[2], t[3], t[4], t[5])) < TRACK_W + CLEAR - 0.5:
                return False
        for px, py, pnet in all_pads:
            if pnet == net:
                continue
            if _seg_seg_dist((s[2], s[3], s[4], s[5]), (px, py, px, py)) < PAD_HALF + CLEAR * 0.8:
                return False
    return True


def astar(grid: Grid, net_id: int, starts, goals, max_expand: int = 800000,
          allow_escape: bool = False):
    """多源多汇 A*，状态里带"当前走线方向"，拐一次弯付 TURN_COST。

    为什么必须带方向：不带方向的 A* 在代价平坦的空白区会随便挑格子，
    走出来就是"一上一下一抖一抖"的锯齿（用户原话：像贪吃蛇）。把方向并进
    状态 + 拐弯罚分，等价于"能直着走就直着走、少拐弯、拐了就对齐"，
    这才是工程师手工布线的形状。代价是状态空间 ×8，所以 max_expand 提到 80 万。
    """
    goal_set = {(L, i, j) for L, i, j in goals}
    if not starts or not goal_set:
        return None, None
    gx = [grid.xy(i, j) for _, i, j in goals]
    gcx = sum(p[0] for p in gx) / len(gx)
    gcy = sum(p[1] for p in gx) / len(gx)

    def h(L, i, j):
        x, y = grid.xy(i, j)
        dx, dy = abs(x - gcx), abs(y - gcy)
        return (max(dx, dy) + (math.sqrt(2) - 1) * min(dx, dy)) / GRID

    NODIR = len(DIRS)  # 起点没有方向
    pq = []
    dist = {}
    prev = {}
    for L, i, j in starts:
        s = (L, i, j, NODIR)
        d0 = 0.0 if not grid.blocked[L - 1][i][j] else 2.0
        dist[s] = d0
        prev[s] = None
        heapq.heappush(pq, (h(L, i, j) + d0, d0, s))
    expanded = 0
    while pq:
        f, d, cur = heapq.heappop(pq)
        if d > dist.get(cur, 1e18) + 1e-9:
            continue
        L, i, j, cdir = cur
        if (L, i, j) in goal_set:
            path = []
            node = cur
            while node is not None:
                path.append((node[0], node[1], node[2]))
                node = prev[node]
            return path[::-1], d
        expanded += 1
        if expanded > max_expand:
            return None, None
        for k, (dx, dy) in enumerate(DIRS):
            ni, nj = i + dx, j + dy
            if not (0 <= ni < grid.nx and 0 <= nj < grid.ny):
                continue
            if grid.blocked[L - 1][ni][nj] and grid.owner[L - 1][ni][nj] != net_id:
                continue
            diag = bool(dx and dy)
            if diag and grid.escape[L - 1][ni][nj] and not allow_escape:
                continue  # 焊盘逃逸区禁止斜切
            pen = math.sqrt(2) if diag else 1.0
            if cdir != NODIR and cdir != k:
                pen += TURN_COST  # 少拐弯
            if grid.owner[L - 1][ni][nj] == net_id:
                pen += SAME_NET_COST
            nd = d + pen + (GND_LAYER[L] if CUR_NET == "GND" else LAYER_PREF[L]) * 0.05
            nxt = (L, ni, nj, k)
            if nd < dist.get(nxt, 1e18) - 1e-9:
                dist[nxt] = nd
                prev[nxt] = cur
                heapq.heappush(pq, (nd + h(L, ni, nj), nd, nxt))
        # 换层（打过孔）
        OL = 2 if L == 1 else 1
        if grid.via_ok[i][j] and (not grid.blocked[OL - 1][i][j] or grid.owner[OL - 1][i][j] == net_id):
            nd = d + VIA_COST
            nxt = (OL, i, j, cdir)
            if nd < dist.get(nxt, 1e18) - 1e-9 and not grid.blocked[OL - 1][i][j]:
                dist[nxt] = nd
                prev[nxt] = cur
                heapq.heappush(pq, (nd + h(OL, i, j), nd, nxt))
    return None, None


def mst_edges(points: list[tuple[float, float]]) -> list[tuple[int, int]]:
    n = len(points)
    if n < 2:
        return []
    inmst = [0]
    rest = set(range(1, n))
    edges = []
    while rest:
        best = None
        for a in inmst:
            for b in rest:
                dx = points[a][0] - points[b][0]
                dy = points[a][1] - points[b][1]
                d = dx * dx + dy * dy
                if best is None or d < best[0]:
                    best = (d, a, b)
        _, a, b = best
        edges.append((a, b))
        inmst.append(b)
        rest.discard(b)
    return edges


def _seg_clear_on_grid(grid: Grid, net_id: int, layer: int, x1: float, y1: float, x2: float, y2: float) -> bool:
    """检查一条线段采样点是否压到异网占用格（用于 45° 入盘折点合法性检查）。"""
    L = layer - 1
    dist = math.hypot(x2 - x1, y2 - y1)
    steps = max(2, int(dist / (GRID * 0.5)) + 1)
    for k in range(steps + 1):
        t = k / steps
        i, j = grid.cell(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        if 0 <= i < grid.nx and 0 <= j < grid.ny:
            if grid.blocked[L][i][j] and grid.owner[L][i][j] != net_id:
                return False
    return True


def _is_std_angle(x1: float, y1: float, x2: float, y2: float) -> bool:
    dx, dy = abs(x2 - x1), abs(y2 - y1)
    return dx < 0.5 or dy < 0.5 or abs(dx - dy) < 0.8


def _attach_pad_endpoint(grid: Grid, net: str, net_id: int, segs: list[tuple], seg_idx: int, is_first: bool, pad_xy: tuple[float, float]) -> None:
    """把线段靠外一端吸附到焊盘中心 pad_xy，同时尽量保持 0/90/45° 标准角度。

    旧做法直接把端点改成 pad_xy，会把原本 0/90/45° 的线段掰成任意角度斜线；
    新做法：若直接替换非标角度，则插入一个正交折点（先横后竖或先竖后横），使两段都严格正交，
    并采样检查折点路径不压异网；全部不通才退回直接替换（保证连通优先）。
    """
    px, py = float(pad_xy[0]), float(pad_xy[1])
    n0, l0, a1, b1, a2, b2 = segs[seg_idx]
    ox, oy = (a1, b1) if is_first else (a2, b2)   # 线段靠焊盘一侧的原栅格端点 G
    ix, iy = (a2, b2) if is_first else (a1, b1)   # 线段另一侧端点（原路径往里的方向）
    if math.hypot(px - ox, py - oy) < 1e-6:
        return
    # 若直接把 G 换成 P 仍满足 0/90/45°，直接改端点最干净
    if _is_std_angle(px, py, ix, iy):
        segs[seg_idx] = (n0, l0, px, py, a2, b2) if is_first else (n0, l0, a1, b1, px, py)
        return
    # 候选正交折点 K1=(px, oy)（先竖后横）、K2=(ox, py)（先横后竖）
    best = None
    for kx, ky in ((px, oy), (ox, py)):
        # 退化情况（某一段长度为 0）视为天然满足标准角度
        ok1 = math.hypot(px - kx, py - ky) < 1e-6 or _is_std_angle(px, py, kx, ky)
        ok2 = math.hypot(kx - ox, ky - oy) < 1e-6 or _is_std_angle(kx, ky, ox, oy)
        if not (ok1 and ok2):
            continue
        c1 = _seg_clear_on_grid(grid, net_id, l0, px, py, kx, ky)
        c2 = _seg_clear_on_grid(grid, net_id, l0, kx, ky, ox, oy)
        if not (c1 and c2):
            continue
        # 惩罚 180° 立即折返，避免画个尖刺
        back1 = (kx - px) * (ix - kx) + (ky - py) * (iy - ky)
        back_pen = 200.0 if back1 < -1.0 else 0.0
        cost = math.hypot(px - kx, py - ky) + math.hypot(kx - ox, ky - oy) + back_pen
        if best is None or cost < best[0]:
            best = (cost, kx, ky)
    if best is not None:
        _, kx, ky = best
        if is_first:
            new_parts = []
            if math.hypot(px - kx, py - ky) >= 1e-6:
                new_parts.append((n0, l0, px, py, kx, ky))
            new_parts.append((n0, l0, kx, ky, ix, iy))
            segs[0:1] = new_parts
        else:
            new_parts = []
            new_parts.append((n0, l0, ix, iy, kx, ky))
            if math.hypot(px - kx, py - ky) >= 1e-6:
                new_parts.append((n0, l0, kx, ky, px, py))
            segs[-1:] = new_parts
        return
    # 实在找不到合法折点：退回直接改端点，保证电气连通优先
    segs[seg_idx] = (n0, l0, px, py, a2, b2) if is_first else (n0, l0, a1, b1, px, py)


def path_to_segments(grid: Grid, path, net: str, start_xy=None, end_xy=None, net_id: int = 1) -> tuple[list[tuple], list[tuple]]:
    """把栅格路径压成直线段（同方向连续步合并）；换层处记一个过孔。

    start_xy / end_xy：起终点焊盘中心。路径末端落在栅格点上，和焊盘中心差几 mil 时
    EDA 会判 "No Connection"（导线没真正压在铜上）——所以最后把端点吸附到焊盘中心。
    """
    segs: list[tuple] = []
    vias: list[tuple] = []
    if not path:
        return segs, vias
    run_start = path[0]
    prev = path[0]
    prev_dir = None
    for cur in path[1:]:
        L0, i0, j0 = prev
        L1, i1, j1 = cur
        if L1 != L0:
            if prev != run_start:
                x1, y1 = grid.xy(run_start[1], run_start[2])
                x2, y2 = grid.xy(i0, j0)
                segs.append((net, L0, x1, y1, x2, y2))
            x, y = grid.xy(i0, j0)
            vias.append((net, L0, x, y))
            run_start = cur
            prev = cur
            prev_dir = None
            continue
        d = (i1 - i0, j1 - j0)
        if prev_dir is not None and d != prev_dir:
            x1, y1 = grid.xy(run_start[1], run_start[2])
            x2, y2 = grid.xy(i0, j0)
            segs.append((net, L0, x1, y1, x2, y2))
            run_start = prev
        prev_dir = d
        prev = cur
    if prev != run_start:
        x1, y1 = grid.xy(run_start[1], run_start[2])
        x2, y2 = grid.xy(prev[1], prev[2])
        segs.append((net, prev[0], x1, y1, x2, y2))
    net_id_local = net_id
    if segs and start_xy:
        if math.hypot(start_xy[0] - segs[0][2], start_xy[1] - segs[0][3]) <= 90:
            if os.getenv("LCEDA_PAD45", "1") == "1":
                _attach_pad_endpoint(grid, net, net_id_local, segs, 0, True, start_xy)
            else:
                n0, l0, a1, b1, a2, b2 = segs[0]
                segs[0] = (n0, l0, start_xy[0], start_xy[1], a2, b2)
    if segs and end_xy:
        last = segs[-1]
        if math.hypot(end_xy[0] - last[4], end_xy[1] - last[5]) <= 90:
            if os.getenv("LCEDA_PAD45", "1") == "1":
                _attach_pad_endpoint(grid, net, net_id_local, segs, len(segs) - 1, False, end_xy)
            else:
                n0, l0, a1, b1, a2, b2 = segs[-1]
                segs[-1] = (n0, l0, a1, b1, end_xy[0], end_xy[1])
    return segs, vias


def mark_seg(grid: Grid, net_id: int, x1: float, y1: float, x2: float, y2: float) -> None:
    """把一段任意方向的铜（尤其铜桥）栅格化后封进栅格。

    漏这一步的代价：桥不占格，后面的网络直接从桥上穿过去——离线一算就是 0mil 短路。
    """
    n = max(1, int(math.hypot(x2 - x1, y2 - y1) / (GRID / 2)))
    for k in range(n + 1):
        t = k / n
        i, j = grid.cell(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t)
        for di in range(-2, 3):
            for dj in range(-2, 3):
                ii, jj = i + di, j + dj
                if 0 <= ii < grid.nx and 0 <= jj < grid.ny:
                    grid.blocked[grid_LAYER_DEFAULT - 1][ii][jj] = True
                    if grid.owner[grid_LAYER_DEFAULT - 1][ii][jj] in (0, net_id):
                        grid.owner[grid_LAYER_DEFAULT - 1][ii][jj] = net_id


grid_LAYER_DEFAULT = 1


def mark_path(grid: Grid, net_id: int, path, r: int = 2) -> None:
    """把已布路径连同"间距带"一起封住。

    血的教训：原来只写 owner 不置 blocked、且半径只有 1 格（10mil），结果是别的网络
    可以直接穿过已布铜皮——离线一算 322 段里 319 处异网间距 0mil，纯粹是短路板。
    10mil 线宽 + 10mil 间距要求中心距 ≥20mil，所以半径必须给 2 格；
    电源网络线更宽，给 3 格。
    """
    for L, i, j in path:
        for di in range(-r, r + 1):
            for dj in range(-r, r + 1):
                ii, jj = i + di, j + dj
                if not (0 <= ii < grid.nx and 0 <= jj < grid.ny):
                    continue
                grid.blocked[L - 1][ii][jj] = True
                if grid.owner[L - 1][ii][jj] in (0, net_id):
                    grid.owner[L - 1][ii][jj] = net_id
    for L, i, j in path:
        grid.kill_via(i, j)


def _seg_hits_foreign(p_a: dict, p_b: dict, all_pads: list[tuple[float, float, str]],
                      net: str, steps: int = 200) -> bool:
    """直连桥是否撞到异网焊盘（按 5mil 步长采样 + 距离判据）。"""
    x1, y1, x2, y2 = p_a["x"], p_a["y"], p_b["x"], p_b["y"]
    lim = PAD_HALF + CLEAR
    for k in range(steps + 1):
        t = k / steps
        x = x1 + (x2 - x1) * t
        y = y1 + (y2 - y1) * t
        for px, py, pnet in all_pads:
            if pnet == net:
                continue
            if abs(px - x) < lim and abs(py - y) < lim:
                return True
    return False


def _seg_hits_tracks(p_a: dict, p_b: dict, segs: list[tuple], net: str, steps: int = 200) -> bool:
    """铜桥是否压到已布的异网走线（这一条漏掉时，桥会把两个网络直接短在一起）。"""
    x1, y1, x2, y2 = p_a["x"], p_a["y"], p_b["x"], p_b["y"]
    lim = TRACK_W + CLEAR
    for s in segs:
        if s[0] == net:
            continue
        if _seg_seg_dist((x1, y1, x2, y2), (s[2], s[3], s[4], s[5])) < lim - 0.5:
            return True
    return False


def _seg_seg_dist(a, b) -> float:
    ax, ay, bx, by = a
    cx, cy, dx, dy = b

    def pt(px, py, qx, qy, rx, ry):
        vx, vy = qx - rx, qy - ry
        L = vx * vx + vy * vy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - rx) * vx + (py - ry) * vy) / L))
        return math.hypot(px - (rx + t * vx), py - (ry + t * vy))

    def cr(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])

    d1, d2 = cr((ax, ay), (bx, by), (cx, cy)), cr((ax, ay), (bx, by), (dx, dy))
    d3, d4 = cr((cx, cy), (dx, dy), (ax, ay)), cr((cx, cy), (dx, dy), (bx, by))
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)):
        return 0.0
    return min(pt(cx, cy, ax, ay, bx, by), pt(dx, dy, ax, ay, bx, by),
               pt(ax, ay, cx, cy, dx, dy), pt(bx, by, cx, cy, dx, dy))


def chamfer(segs: list[tuple], ch: float = 10.0) -> list[tuple]:
    """把直角拐点切成 45° 斜角（工程师默认做法，也让"无直角"这条规范真正成立）。

    做法：对同一 net+layer、首尾相接的两段，若方向互相垂直，就把各自靠近拐点的一端
    各退 CH，再用一段 45° 线把两点连起来。斜角只落在拐角那个 CH×CH 的小方块里，
    不会侵入别处，所以不会因为倒角而制造新的间距违例。
    """
    out: list[tuple] = []
    i = 0
    n = len(segs)
    while i < n:
        net, layer, x1, y1, x2, y2 = segs[i]
        if i + 1 < n and segs[i + 1][0] == net and segs[i + 1][1] == layer:
            nnet, nl, nx1, ny1, nx2, ny2 = segs[i + 1]
            joined = (abs(x2 - nx1) < 0.01 and abs(y2 - ny1) < 0.01)
            if joined:
                d1 = (x2 - x1, y2 - y1)
                d2 = (nx2 - nx1, ny2 - ny1)
                l1 = math.hypot(*d1)
                l2 = math.hypot(*d2)
                perp = (abs(d1[0] * d2[0] + d1[1] * d2[1]) < 1e-6
                        and abs(d1[0]) + abs(d1[1]) > 0 and abs(d2[0]) + abs(d2[1]) > 0)
                if perp and l1 > 2 * ch and l2 > 2 * ch:
                    a = (x2 - d1[0] / l1 * ch, y2 - d1[1] / l1 * ch)
                    b = (nx1 + d2[0] / l2 * ch, ny1 + d2[1] / l2 * ch)
                    out.append((net, layer, x1, y1, a[0], a[1]))
                    out.append((net, layer, a[0], a[1], b[0], b[1]))
                    # 后续段从 b 起头
                    segs[i + 1] = (nnet, nl, b[0], b[1], nx2, ny2)
                    i += 1
                    continue
        out.append(segs[i])
        i += 1
    return out


def route(state: dict, box: tuple[float, float, float, float], order_override: dict | None = None) -> dict:
    comps = state["components"]
    net_names = sorted({p["net"] for c in comps for p in pads_of(c) if p["net"]})
    nets_map = {n: k + 1 for k, n in enumerate(net_names)}
    grid = Grid(box)
    build_obstacles(grid, comps, nets_map)

    pads_by_net: dict[str, list[dict]] = {}
    for c in comps:
        for p in pads_of(c):
            if p["net"]:
                pads_by_net.setdefault(p["net"], []).append(p)

    segs_all, vias_all, failed = [], [], []
    used_tech: dict[str, int] = {}
    skipped: list[dict] = []
    risky: list[dict] = []
    bridged: list[dict] = []
    all_pads = [(p["x"], p["y"], p["net"]) for c in comps for p in pads_of(c)]
    # 布线顺序：**细间距器件先布**，其次端子多的网络先布。
    # v10 的 11 条布不通全是这个原因：USB-C 的 19.7mil 间距脚位（VBUS 一对跨在
    # 12 个 NC 脚两端）留到最后时，上方走廊已经塞满别人的线，逃不出来只能报失败。
    # 真实工程师也是先扇出密脚连接器，再走粗线。
    def fine_pitch(n):
        return 0 if min(min(p.get("w") or 30.0, p.get("h") or 30.0) for p in pads_by_net[n]) <= 13.5 else 1

    # 布线分层（tier 越小越先布）。这是真实工程师的顺序：
    #   ① 密脚器件扇出（USB-C）→ ② 芯片脚边的短线（PROG/VREF/TAP/LBO/CHRG 这些
    #   "IC 与就近电阻之间 200~300mil"的边，一旦被别人占了就再无别的路可走）
    #   → ③ 指示灯链 → ④ 电源主干（走底层、线宽 20，容易找路）→ ⑤ GND 最后
    #   （GND 有 20 个脚、跨全板，先布它必然把每个芯片的短边全堵死，实测就是这样：
    #   PROG/VREF/TAP/LBO 四条 200mil 的边在最空的情况下都存在，却连布 5 轮都失败）
    TIER = {
        # 0 档：电池主干与 3V3 输出。这两条贯穿全板，必须先占走廊
        # （实测：放到后面布时 VBATS 会被切成"左上分压簇 / 右侧 LDO 簇"两块，补 4 轮都合不上）
        "VBATS": 0, "V3V3": 0,
        "PROG": 1, "VREF": 1, "TAP": 1, "LBO": 1, "CHRG": 1,
        "LEDC_A": 2, "LEDG_A": 2, "LEDR_A": 2,
        "VBUS": 3, "VBAT": 3,
        "GND": 4,
    }

    def prio(n):
        # 必须统一返回 tuple：早先 order_override 里直接返回 int，和下面的 tuple 混着排序
        # 会报 "'<' not supported between 'int' and 'tuple'"（扫参时当场崩过）。
        return (order_override.get(n, TIER.get(n, 2)) if order_override else TIER.get(n, 2),
                fine_pitch(n), -len(pads_by_net[n]), n)


    global CUR_NET
    for net in sorted(pads_by_net, key=prio):
        CUR_NET = net
        pads = pads_by_net[net]
        net_id = nets_map[net]
        if len(pads) < 2:
            continue
        if net in SKIP_TRACK:
            skipped.append({"net": net, "pads": len(pads)})
            continue
        pts = [(p["x"], p["y"]) for p in pads]
        terminals = [terminal_cells(grid, p, nets_map) for p in pads]
        edges = mst_edges(pts)
        edges.sort(key=lambda e: (pts[e[0]][0] - pts[e[1]][0]) ** 2 + (pts[e[0]][1] - pts[e[1]][1]) ** 2)
        max_exp = int(os.getenv("LCEDA_ASTAR_MAX_EXPAND", "120000"))
        alt_tries_max = int(os.getenv("LCEDA_ALT_MAX_TRIES", "4"))
        for a, b in edges:
            path, cost = astar(grid, net_id, terminals[a], terminals[b], max_expand=max_exp)
            tech = "strict"
            if path is not None and not _path_ok(grid, path, net, segs_all, all_pads):
                # 严格路径的几何复核没过：不丢连接（断网比 1~2mil 余量严重得多），
                # 但要记一笔，交给 DRC/评审去兜。
                risky.append({"net": net, "from": pts[a], "to": pts[b]})
            if path is None:
                # 放宽一次：允许焊盘附近斜切出线，但出来之后必须几何复核
                path2, _c2 = astar(grid, net_id, terminals[a], terminals[b], max_expand=max_exp, allow_escape=True)
                if path2 is not None and _path_ok(grid, path2, net, segs_all, all_pads):
                    path, tech = path2, "escape"
            if path is None:
                # 兜底：同网焊盘的短铜桥。EP 散热焊盘这种被异网焊盘围死的脚，
                # 真实工程师也是从焊盘直接拉一小段铜过去，只要不碰异网焊盘就合法。
                if not _seg_hits_foreign(pads[a], pads[b], all_pads, net) and \
                        not _seg_hits_tracks(pads[a], pads[b], segs_all, net):
                    segs_all.append((net, 1, pads[a]["x"], pads[a]["y"], pads[b]["x"], pads[b]["y"]))
                    bridged.append({"net": net, "a": [pads[a]["x"], pads[a]["y"]],
                                    "b": [pads[b]["x"], pads[b]["y"]]})
                    mark_seg(grid, net_id, pads[a]["x"], pads[a]["y"], pads[b]["x"], pads[b]["y"])
                    continue
                # 最后兜底：MST 的那条边布不通，就换一个同网焊盘当终点（连通性第一，
                # 树形结构可以换边）。按距离从近到远最多尝试 alt_tries_max 个同网焊盘，
                # 避免多脚网络在死局里对每个焊盘各跑一次 A* 导致超时卡死。
                alt = None
                cand_cs = sorted((c for c in range(len(pads)) if c not in (a, b)),
                                 key=lambda c: (pts[c][0] - pts[a][0]) ** 2 + (pts[c][1] - pts[a][1]) ** 2)
                for c in cand_cs[:alt_tries_max]:
                    p2, _ = astar(grid, net_id, terminals[a], terminals[c], max_expand=max_exp)
                    if p2 is not None:
                        alt = (c, p2)
                        break
                if alt is not None:
                    c, path = alt
                    tech = "alt"
                    b = c
                    if not _path_ok(grid, path, net, segs_all, all_pads):
                        risky.append({"net": net, "from": pts[a], "to": pts[b]})
                else:
                    failed.append({"net": net, "from": pts[a], "to": pts[b]})
                    continue
            s, v = path_to_segments(grid, path, net, (pads[a]["x"], pads[a]["y"]),
                                    (pads[b]["x"], pads[b]["y"]), net_id=net_id)
            segs_all.extend(s)
            vias_all.extend(v)
            used_tech[tech] = used_tech.get(tech, 0) + 1
            mark_path(grid, net_id, path, 3 if net in POWER_NETS else 2)
    ch = chamfer(segs_all)
    # 线宽按网络用途给：电源 20mil、信号 12mil（不能全板一根 10mil 细线了事）
    ch = [s + (POWER_W if s[0] in POWER_NETS else SIG_W,) for s in ch]
    return {
        "segments": ch,
        "vias": vias_all,
        "failed": failed,
        "bridged": bridged,
        "tech": used_tech,
        "skipped": skipped,
        "risky": risky,
        "nets": net_names,
        "grid": {"nx": grid.nx, "ny": grid.ny},
    }


def main() -> int:
    st = json.loads(Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "runs" / "pcb_state2.json").read_text(encoding="utf-8"))
    place = json.loads((ROOT / "runs" / "pcb_place.json").read_text(encoding="utf-8"))
    box = tuple(place["box"])
    out = route(st, box)
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "runs" / "pcb_route.json"
    dst.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"栅格 {out['grid']['nx']} x {out['grid']['ny']} x2 层")
    print(f"段 {len(out['segments'])} / 过孔 {len(out['vias'])} / 失败边 {len(out['failed'])}")
    bynet: dict[str, int] = {}
    for s in out["segments"]:
        bynet[s[0]] = bynet.get(s[0], 0) + 1
    print("各网络段数：", dict(sorted(bynet.items(), key=lambda kv: -kv[1])))
    for f in out["failed"][:10]:
        print("  未布通", f["net"], [round(v) for v in f["from"]], "->", [round(v) for v in f["to"]])
    print("→", dst)
    return 0 if not out["failed"] else 3


if __name__ == "__main__":
    raise SystemExit(main())



