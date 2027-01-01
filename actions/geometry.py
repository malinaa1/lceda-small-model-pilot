"""确定性几何内核：嘉立创 EDA 原理图正交布线的全部几何判定。

为什么这里不交给模型（哪怕换成 1B 甚至更大的模型）：
    坐标对齐、线段相交、引脚避让都是**精确判定**，错 1 个单位就短路。
    实测证据（v3 adapter 的 L1 评测失败项）：
      - b31：把「宽高」和「左上角坐标」对调；
      - b36：只给两个点，要求 45°，算出来 13°。
    模型连"坐标算对"都不稳，加一个 1B 模型只会更慢更飘、还占 GPU/内存。
    所以本模块全部是纯函数：可单测、可复现、零内存占用、微秒级。

与 EDA 的耦合点只有一个：本模块不知道线上画了什么，障碍集合由调用方
（executor）通过回读 EDA 后传入。
"""

from __future__ import annotations

from typing import Any, Iterable

LEAD = 30  # 引脚外侧引出长度：避免走线压到同一器件的另一个引脚

Point = tuple[float, float]
Seg = tuple[Point, Point]


# ---------------------------------------------------------------- 引脚引出
def lead_point(pt: dict[str, Any], length: int = LEAD) -> list[int]:
    """引脚沿它自己的朝向（side）向外引出一点。

    side 缺失时原样返回（调用方会退化成中点拐弯）。
    已知朝向只有 left/right/top(bottom)，与嘉立创引脚几何一致：
      R 水平摆放 -> 1 在 left、2 在 right；
      C 竖直摆放 -> 1 在 bottom、2 在 top。
    """
    x, y = int(pt["x"]), int(pt["y"])
    side = (pt.get("side") or "").lower()
    if side == "left":
        return [x - length, y]
    if side == "right":
        return [x + length, y]
    if side in {"top", "up"}:
        return [x, y + length]
    if side in {"bottom", "down"}:
        return [x, y - length]
    return [x, y]


# ---------------------------------------------------------------- 正交路径
def ortho_path(a: dict[str, Any], b: dict[str, Any]) -> list[list[int]]:
    """两个引脚之间生成横平竖直的折线，并且从各自的引脚外侧进入。

    实测教训（L2 分压题 STEP 04 R3.1 -> R2.1）：
      只在 x 中点拐一次、不看引脚朝向，于是这条线从右侧进入 R2 的左引脚，
      途中压过 R2.2（右引脚）已接 GND 的水平线；嘉立创把几何重叠判定为电气相连，
      整条 VADC 网络被 GND 吞掉，网表 12 个引脚全变 GND。
    规则：先沿 side 引出 LEAD -> 竖直段贴目标引出点 x -> 从外侧进入目标引脚。
    """
    ax, ay, bx, by = int(a["x"]), int(a["y"]), int(b["x"]), int(b["y"])
    la = lead_point(a)
    lb = lead_point(b)
    if [ax, ay] == la and [bx, by] == lb:
        # 没有朝向信息：退化成中点拐弯
        if ax == bx or ay == by:
            return [[ax, ay], [bx, by]]
        mid = _snap5((ax + bx) / 2.0)
        return [[ax, ay], [mid, ay], [mid, by], [bx, by]]

    lx1, ly1 = la
    lx2, ly2 = lb
    pts: list[list[int]] = [[ax, ay], [lx1, ly1]]
    if lx1 != lx2 or ly1 != ly2:
        # 拐点取法取决于目标引脚的朝向：
        #  - 目标是水平引脚（left/right）：先竖直到目标引出点 y，再水平进入。
        #  - 目标是竖直引脚（top/bottom）：必须先把 y 走到引出点，再水平过去、最后竖直进入。
        #    实测（L2_05 R3.2 -> C1.1）：C 的引脚在 (560,380)/(560,420)，
        #    若仍用「先水平到 x=560」，环境会把这段水平线放在 y=400（电容中心）上，
        #    正好横穿 C1 本体；(560,400)->(560,350) 又沿 x=560 穿过本体中央。
        #    改成 (390,400)->(390,350)->(560,350)->(560,380) 后完全绕开本体。
        side_b = (b.get("side") or "").lower()
        vertical_b = side_b in {"top", "up", "bottom", "down"}
        if vertical_b:
            if ly1 != ly2:
                pts.append([lx1, ly2])
            if lx1 != lx2:
                pts.append([lx2, ly2])
        else:
            if ly1 != ly2:
                pts.append([lx2, ly1])
            pts.append([lx2, ly2])
    if [lx2, ly2] != [bx, by]:
        pts.append([bx, by])
    out: list[list[int]] = []
    for p in pts:
        if not out or out[-1] != p:
            out.append(p)
    return out


def path_candidates(a: dict[str, Any], b: dict[str, Any]) -> list[list[list[int]]]:
    """同一对引脚的多条候选路径，按"最可能干净"排序，供逐条试。"""
    out = [ortho_path(a, b)]
    ax, ay, bx, by = int(a["x"]), int(a["y"]), int(b["x"]), int(b["y"])
    la, lb = lead_point(a), lead_point(b)
    # 中途上下绕开，避免与已布线的同 y 段重叠
    for dy in (-60, 60):
        # 中点必须先对齐 5 栅格再偏移：两个 on-grid 引脚的和可能为奇数（如 580+565），
        # 直接 //2 得到 572 这类离格坐标，EDA DRC 会对整条线报 NETOBJECTONGRID。
        midy = _snap5((la[1] + lb[1]) / 2.0) + dy
        out.append([[ax, ay], la, [la[0], midy], [lb[0], midy], lb, [bx, by]])
    # 绕到两点上方/下方再水平过去
    for dy in (-90, 90):
        midy = min(ay, by) - abs(dy) if dy < 0 else max(ay, by) + abs(dy)
        out.append([[ax, ay], la, [la[0], midy], [lb[0], midy], lb, [bx, by]])
    seen: set[tuple] = set()
    uniq: list[list[list[int]]] = []
    for p in out:
        key = tuple(tuple(pt) for pt in p)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    return uniq


# ---------------------------------------------------------------- 相交判定
def _cross(o: Point, a: Point, b: Point) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def _within(o: Point, a: Point, b: Point, tol: float = 0.5) -> bool:
    return (
        min(o[0], a[0]) - tol <= b[0] <= max(o[0], a[0]) + tol
        and min(o[1], a[1]) - tol <= b[1] <= max(o[1], a[1]) + tol
    )


def seg_intersect(p1: Point, p2: Point, q1: Point, q2: Point) -> bool:
    """两条线段是否相交或接触（含共线重叠、T 形接触、端点落在对方线上）。"""
    d1 = _cross(q1, q2, p1)
    d2 = _cross(q1, q2, p2)
    d3 = _cross(p1, p2, q1)
    d4 = _cross(p1, p2, q2)
    if ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and (
        (d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0)
    ):
        return True
    if abs(d1) < 0.5 and _within(q1, q2, p1):
        return True
    if abs(d2) < 0.5 and _within(q1, q2, p2):
        return True
    if abs(d3) < 0.5 and _within(p1, p2, q1):
        return True
    if abs(d4) < 0.5 and _within(p1, p2, q2):
        return True
    return False


def point_on_segment(px: float, py: float, a: Point, b: Point, tol: float = 1.0) -> bool:
    if min(a[0], b[0]) - tol <= px <= max(a[0], b[0]) + tol and (
        min(a[1], b[1]) - tol <= py <= max(a[1], b[1]) + tol
    ):
        # 必须真的落在线上（避免把矩形包围盒内的点都算进来）
        cross = abs(_cross(a, b, (px, py)))
        length = max(abs(b[0] - a[0]), abs(b[1] - a[1])) or 1.0
        return cross / length <= tol
    return False


# ---------------------------------------------------------------- 冲突判定
def _seg_crosses_rect(a: Point, b: Point, rect: tuple[float, float, float, float]) -> bool:
    """线段是否穿过矩形的**内部**（贴着边界走不算）。

    实测动机（L2_07 反接保护）：D1.2 与 D2.2 都在各自符号的右侧，
    两者直连就必然横穿 D2 本体。嘉立创不会报错，只会在画布上压出一条穿器件的线，
    网表还是通的，但排版判据 wire_over_comp 会亮红灯。
    所以本体必须当成硬障碍参与选路，而不是等画完再补救。
    """
    x1, y1, x2, y2 = rect
    ax, ay = a
    bx, by = b
    lo_x, hi_x = sorted((ax, bx))
    lo_y, hi_y = sorted((ay, by))
    if abs(ay - by) <= 0.5:  # 水平段
        if not (y1 + 1 < ay < y2 - 1):
            return False
        return min(hi_x, x2) - max(lo_x, x1) > 1
    if abs(ax - bx) <= 0.5:  # 竖直段
        if not (x1 + 1 < ax < x2 - 1):
            return False
        return min(hi_y, y2) - max(lo_y, y1) > 1
    # 斜段（正常正交布线不该出现）：按与矩形四条边求交的粗判
    edges = [
        ((x1, y1), (x2, y1)),
        ((x2, y1), (x2, y2)),
        ((x2, y2), (x1, y2)),
        ((x1, y2), (x1, y1)),
    ]
    return any(seg_intersect(a, b, p, q) for p, q in edges)


def path_conflict(
    path: Iterable[Iterable[float]],
    pins: Iterable[tuple[float, float, str]],
    segs: Iterable[Seg],
    endpoints: set[str],
    bodies: Iterable[tuple[str, tuple[float, float, float, float]]] | None = None,
) -> str | None:
    """返回冲突说明；None 表示这条路径几何上干净。

    pins: [(x, y, "R1.1")]，endpoints 是本条线两端自己的引脚名（允许落在它们身上）。
    segs: 画布上已有导线的段列表 —— 压到任何一段都可能被判成电气相连。
    bodies: [(名字, (x1,y1,x2,y2))] 器件本体矩形 —— 导线不许穿过器件内部。
    """
    pts = [tuple(p) for p in path]
    pin_list = list(pins)
    seg_list = list(segs)
    body_list = list(bodies or [])
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        for px, py, label in pin_list:
            if label in endpoints:
                continue
            if (px, py) in (a, b):
                return f"段 {a}->{b} 端点正好落在别的引脚 {label}"
            if point_on_segment(px, py, a, b):
                return f"段 {a}->{b} 压过引脚 {label}@({px},{py})"
        for name, rect in body_list:
            if _seg_crosses_rect(a, b, rect):
                return f"段 {a}->{b} 穿过 {name} 本体 {rect}"
        for q1, q2 in seg_list:
            if seg_intersect(a, b, q1, q2):
                # 允许在本段端点处接触已有导线 —— 这是「接到已有网络」的 T 接，不是穿越。
                if a in (q1, q2) or b in (q1, q2):
                    continue
                # 端点落在已有段「内部」时，要看方向：
                #   垂直相交 = 合法的 T 接（L2_07 v4：C2.1 挂到 VPROT 干线中段，
                #             旧的 `a/b == q1/q2` 判据把这种接法全部拒绝，拓扑根本画不出来）；
                #   共线重叠 = 会被 EDA 合并成一条线、合并后删不回来（L2_02 STEP 07/09 真实事故），
                #             必须继续拒绝。
                # 几何层不掌握网络名，所以这里只做方向裁决，是否短路交给画后回读的 stolen 校验。
                collinear = (b[0] - a[0]) * (q2[1] - q1[1]) == (b[1] - a[1]) * (q2[0] - q1[0])
                if not collinear and (
                    point_on_segment(a[0], a[1], q1, q2) or point_on_segment(b[0], b[1], q1, q2)
                ):
                    continue
                return f"段 {a}->{b} 与已有导线 {q1}->{q2} 相交"
    return None


def first_clean_path(
    a: dict[str, Any],
    b: dict[str, Any],
    pins: Iterable[tuple[float, float, str]],
    segs: Iterable[Seg],
    endpoints: set[str],
    bodies: Iterable[tuple[str, tuple[float, float, float, float]]] | None = None,
) -> tuple[list[list[int]] | None, list[str]]:
    """按候选顺序挑第一条干净路径；返回 (路径, 被拒原因列表)。"""
    rejected: list[str] = []
    for cand in path_candidates(a, b):
        why = path_conflict(cand, pins, segs, endpoints, bodies)
        if why:
            rejected.append(why)
            continue
        return cand, rejected
    return None, rejected


# ---------------------------------------------------------------- 电源端口摆放
PORT_STEM = 40      # 端口从引脚向外的标准引出长度
GRID_STEP = 5       # 原理图栅格 0.05 inch = 5（单位 10 mil）；端口偏离会报 NETOBJECTONGRID
GROUND_STYLES = {"gnd", "agnd", "pgnd"}

BODY_HALF = 8       # 水平器件本体在引脚行上下各扩 8
BODY_DEPTH = 16     # 只有单侧引脚（连接器/三脚管）时本体朝引脚反方向的默认纵深
SIDE_ALIASES = {
    "left": "left", "right": "right",
    "top": "top", "up": "top",
    "bottom": "bottom", "down": "bottom",
}


def component_body(pins: Iterable[tuple]) -> tuple[float, float, float, float] | None:
    """由引脚 (x, y, side) 推器件本体矩形 (x1, y1, x2, y2)；不足两脚返回 None。

    规则：引脚端点在本体边缘上，本体在引脚朝向的反侧——
      左脚 → 本体在其右侧；右脚 → 左侧；顶脚 → 下侧；底脚 → 上侧。
    左右两侧都有脚（IC/电阻）：本体夹在两列之间；只有单列左脚（排针/Type-C）：
    本体从引脚列朝右纵深 BODY_DEPTH；左+顶/底脚（SOT23 竖排）：本体从左脚列起、
    覆盖顶/底脚所在列；纯顶/底脚（电容）：本体夹在上下脚之间、左右各扩 BODY_HALF。
    无任何朝向信息时退回旧的包围盒启发式（sx>=sy 横、否则竖）。
    """
    pts: list[tuple[int, int, str]] = []
    for p in pins:
        x, y = p[0], p[1]
        side = str(p[2] if len(p) > 2 else "").lower()
        pts.append((int(x), int(y), SIDE_ALIASES.get(side, "")))
    if len(pts) < 2:
        return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    lefts = [p for p in pts if p[2] == "left"]
    rights = [p for p in pts if p[2] == "right"]
    tops = [p for p in pts if p[2] == "top"]
    bots = [p for p in pts if p[2] == "bottom"]
    if not (lefts or rights or tops or bots):
        sx, sy = max(xs) - min(xs), max(ys) - min(ys)
        if sx >= sy:
            return (min(xs) + 6, min(ys) - 8, max(xs) - 6, max(ys) + 8)
        return (min(xs) - 8, min(ys) + 6, max(xs) + 8, max(ys) - 6)
    if lefts or rights:
        x1 = float(max(p[0] for p in lefts)) if lefts else float(min(p[0] for p in rights) - BODY_DEPTH)
        if rights:
            x2 = float(min(p[0] for p in rights))
        else:
            x2 = x1 + BODY_DEPTH
            tb = tops + bots
            if tb:
                x2 = max(x2, float(max(p[0] for p in tb)) + 4.0)
        y1 = float(max(p[1] for p in bots)) if bots else float(min(ys) - BODY_HALF)
        y2 = float(min(p[1] for p in tops)) if tops else float(max(ys) + BODY_HALF)
    else:
        x1 = float(min(xs) - BODY_HALF)
        x2 = float(max(xs) + BODY_HALF)
        y1 = float(max(p[1] for p in bots)) if bots else float(min(ys) - BODY_DEPTH)
        y2 = float(min(p[1] for p in tops)) if tops else float(max(ys) + BODY_DEPTH)
    if x2 - x1 < 2 or y2 - y1 < 2:
        return None
    return (x1, y1, x2, y2)


def _snap5(v: float) -> int:
    return int(round(v / GRID_STEP)) * GRID_STEP


def _signed_shift(offset, default_sign: int) -> int:
    """把 offset 变成带符号的 5 栅格位移：None→按默认方向 40；0→直出 0；非 0→保号对齐、最小 5。"""
    if offset is None:
        return default_sign * PORT_STEM
    val = float(offset)
    if val == 0:
        return 0
    sign = 1 if val > 0 else -1
    mag = abs(_snap5(val))
    if mag < GRID_STEP:
        mag = GRID_STEP
    return sign * mag


def attach_port_geometry(x: float, y: float, side: str, style: str, offset=None) -> tuple[int, int, list[list[int]]]:
    """电源/地端口摆放几何（纯函数）：返回 (端口x, 端口y, 导线折点列表)。

    规则：
      - 省略 offset：power 朝上、gnd 朝下（电源朝上、地朝下）；上下侧引脚则沿引脚向外直出。
      - offset == 0：直出（左右脚水平、上下脚垂直）。
      - 显式 offset≠0：正=上/右，负=下/左；幅值对齐 5 栅格，最小 5。
      - 端口坐标一律对齐 5 栅格。
    """
    is_gnd = str(style or "").lower() in GROUND_STYLES
    default_sign = -1 if is_gnd else 1
    if side in ("left", "right"):
        dy = _signed_shift(offset, default_sign)
        ex = x - PORT_STEM if side == "left" else x + PORT_STEM
        px, py = _snap5(ex), _snap5(y + dy)
        # 先沿引脚朝向水平走到端口列（保持引脚原 y，即使 y 离格），再竖直挪到端口 y：
        # 保证任意输入下折线都是正交的（EDA 拒绝斜线导线）。
        pts = [[int(x), int(y)], [px, int(y)]]
        if py != int(y):
            pts.append([px, py])
        return px, py, pts
    # top / bottom（未知 side 按 top 处理）
    dx = 0 if offset in (None, 0) else _signed_shift(offset, 1)
    ey = y + PORT_STEM if side not in ("bottom", "down") else y - PORT_STEM
    px, py = _snap5(x + dx), _snap5(ey)
    # 先沿引脚朝向竖直走到端口行，再水平挪到端口 x（离格引脚也不产生斜线）。
    pts = [[int(x), int(y)], [int(x), py]]
    if px != int(x):
        pts.append([px, py])
    return px, py, pts
