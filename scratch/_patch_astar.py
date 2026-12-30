"""把 route.py 的 astar 换成"带方向状态 + 拐弯惩罚"的版本，治锯齿抖动。"""
import io, re, sys
p = r"D:\MOD\LCEDA-PILOT\pcb\route.py"
t = io.open(p, encoding="utf-8").read()

new = '''def astar(grid: Grid, net_id: int, starts, goals, max_expand: int = 800000,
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
            nd = d + pen + LAYER_PREF[L] * 0.05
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


'''

i0 = t.index("def astar(")
i1 = t.index("def mst_edges(")
t = t[:i0] + new + t[i1:]

if "TURN_COST =" not in t:
    t = t.replace(
        "DIAG_PEN = 1.0",
        "DIAG_PEN = 1.0\nTURN_COST = 1.8      # 拐一次弯 ≈ 多走 18mil：能直着走就直着走，治锯齿",
    )
io.open(p, "w", encoding="utf-8").write(t)
print("patched", "TURN_COST" in t)
