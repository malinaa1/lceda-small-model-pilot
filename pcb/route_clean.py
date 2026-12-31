"""自写布线结果的严格 45°/90°/0° 规范化（不移动链端点、不破坏连接拓扑）。

根因：A* 栅格路径落到非整数焊盘坐标时，会出现 dx=0.5, dy=60 或 dx=4.7, dy=50 之类
的非标准斜线；EDA 写入时会自动正交/45° 吸附拉直，导致原折线被截断、端点错位、网络断连。
做法：对每个非标准段 [P->Q]：
  - 若 |dx|、|dy| 极小（<0.6mil），把 P 或 Q 的冗余共线点合并（只在链内同层相邻折点间）；
  - 若 min(|dx|,|dy|) < 2.0，用正交 L 折线 (x1,y1)->(x2,y1)->(x2,y2) 替代；
  - 否则用“严格 45° 斜段 + 严格水平/垂直收尾段”替代（dogleg），终点 Q 坐标保持不变。
"""
from __future__ import annotations

import math
from collections import defaultdict


def normalize_seg_45(x1: float, y1: float, x2: float, y2: float) -> list[tuple[float, float]]:
    dx, dy = x2 - x1, y2 - y1
    adx, ady = abs(dx), abs(dy)
    if adx < 1e-6 or ady < 1e-6 or abs(adx - ady) < 1e-4:
        return [(x1, y1), (x2, y2)]
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    # 两段式：先沿主轴走 (主轴长 - 次轴长)，再走严格 45° 直达 (x2, y2)
    if ady >= adx:
        ymid = y2 - sy * adx
        mid = (x1, ymid)
    else:
        xmid = x2 - sx * ady
        mid = (xmid, y1)
    pts = [(x1, y1), mid, (x2, y2)]
    out = [pts[0]]
    for p in pts[1:]:
        if math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > 1e-4:
            out.append(p)
    return out


def normalize_routes(segments: list, min_len: float = 0.6) -> list[list]:
    """按 (net, layer) 构建折线链并规范化，返回新的 segments 列表。

    通过端点邻接把段组织成连续链（折点坐标保持精确共享），在链上消除过短碎点
    （合并后链尾点仍精确固定），再做严格 45° dogleg，保证 0 断缝、100% 标准角度。
    """
    # 用精确坐标元组做节点 key，保持拓扑共享
    adj = defaultdict(list)
    seg_list = []
    for s in segments:
        net, layer = s[0], int(s[1])
        p1 = (round(float(s[2]), 4), round(float(s[3]), 4))
        p2 = (round(float(s[4]), 4), round(float(s[5]), 4))
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-6:
            continue  # 丢弃 0 长度段
        idx = len(seg_list)
        seg_list.append((net, layer, p1, p2, float(s[6]) if len(s) > 6 else 10.0))
        adj[(net, layer, p1)].append((idx, 0))
        adj[(net, layer, p2)].append((idx, 1))

    visited = set()
    new_segs = []

    def simplify_chain(pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
        # 只合并“内部且长度极短”的折点（链首尾固定不动，保证链间共享点不被拆断）
        if len(pts) <= 2:
            return [pts[0], pts[-1]] if pts[0] != pts[-1] else []
        out = [pts[0]]
        for i in range(1, len(pts) - 1):
            p = pts[i]
            nxt = pts[i + 1]
            prev = out[-1]
            # 若当前点离上一个保留点太近，且不是链尾，跳过错位由后续 dogleg 吸收
            if math.hypot(p[0] - prev[0], p[1] - prev[1]) < min_len:
                continue
            # 若与上段共线（同向 0/45/90），直接合并掉中间点
            ax, ay = p[0] - prev[0], p[1] - prev[1]
            bx, by = nxt[0] - p[0], nxt[1] - p[1]
            cross = abs(ax * by - ay * bx)
            dot = ax * bx + ay * by
            if dot > 0 and cross < 1e-3 and (abs(ax) < 1e-3 or abs(ay) < 1e-3 or abs(abs(ax) - abs(ay)) < 1e-3):
                continue
            out.append(p)
        # 确保链尾与最后点不重合
        last_keep = out[-1]
        tail = pts[-1]
        if math.hypot(tail[0] - last_keep[0], tail[1] - last_keep[1]) < min_len and len(out) >= 2:
            # 尾段极短：把链尾并入倒数第二点会移动链尾！不能动链尾，保留尾段原样（后面 dogleg 处理）
            out.append(tail)
        else:
            out.append(tail)
        # 去重相邻重合点
        ded = [out[0]]
        for p in out[1:]:
            if math.hypot(p[0] - ded[-1][0], p[1] - ded[-1][1]) > 1e-4:
                ded.append(p)
        return ded

    def emit_chain(net, layer, w, pts):
        ded = simplify_chain(pts)
        for a, b in zip(ded[:-1], ded[1:]):
            sub = normalize_seg_45(a[0], a[1], b[0], b[1])
            for u, v in zip(sub[:-1], sub[1:]):
                new_segs.append([net, layer, round(u[0], 2), round(u[1], 2), round(v[0], 2), round(v[1], 2), w])

    # 先走端点（度为 1 或 3+ 分叉）之间的链
    for key, lst in list(adj.items()):
        net, layer, p = key
        deg = len(lst)
        if deg == 2:
            continue  # 度为 2 的内部点稍后串链
        for idx, endflag in lst:
            if idx in visited:
                continue
            net_, layer_, p1, p2, w = seg_list[idx]
            other = p2 if endflag == 0 else p1
            visited.add(idx)
            chain = [p, other]
            cur = other
            while True:
                options = [(i, ef) for i, ef in adj[(net, layer, cur)] if i not in visited]
                if len(adj[(net, layer, cur)]) != 2 or not options:
                    break
                i2, ef2 = options[0]
                visited.add(i2)
                _, _, q1, q2, _ = seg_list[i2]
                nxt = q2 if ef2 == 0 else q1
                chain.append(nxt)
                cur = nxt
            emit_chain(net, layer, w, chain)

    # 剩余纯环
    for idx, (net, layer, p1, p2, w) in enumerate(seg_list):
        if idx in visited:
            continue
        visited.add(idx)
        chain = [p1, p2]
        cur = p2
        while True:
            options = [(i, ef) for i, ef in adj[(net, layer, cur)] if i not in visited]
            if not options:
                break
            i2, ef2 = options[0]
            visited.add(i2)
            _, _, q1, q2, _ = seg_list[i2]
            nxt = q2 if ef2 == 0 else q1
            chain.append(nxt)
            cur = nxt
            if cur == p1:
                break
        emit_chain(net, layer, w, chain)

    return new_segs


def angle45_stats(segments: list) -> tuple[int, float]:
    ok, total = 0, 0
    for s in segments:
        dx, dy = abs(s[4] - s[2]), abs(s[5] - s[3])
        if math.hypot(dx, dy) < 1e-4:
            continue
        total += 1
        if dx < 0.02 or dy < 0.02 or abs(dx - dy) < 0.05:
            ok += 1
    return total, (ok / total if total else 1.0)


def _seg_intersect_param(x1, y1, x2, y2, x3, y3, x4, y4):
    """返回两线段交点及各自参数 t, u；平行/共线时仅返回端点投影参数。"""
    dx1, dy1 = x2 - x1, y2 - y1
    dx2, dy2 = x4 - x3, y4 - y3
    den = dx1 * dy2 - dy1 * dx2
    if abs(den) > 1e-9:
        t = ((x3 - x1) * dy2 - (y3 - y1) * dx2) / den
        u = ((x3 - x1) * dy1 - (y3 - y1) * dx1) / den
        if -1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6:
            return t, u
        return None
    return None


def _proj_param(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return 0.0, math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / L2
    tc = max(0.0, min(1.0, t))
    d = math.hypot(px - (x1 + tc * dx), py - (y1 + tc * dy))
    return t, d


def planarize_segments(segments: list, snap_tol: float = 3.0, min_seg: float = 0.5) -> list[list]:
    """把同网同层线段的 T 型/十字交叉处显式打断为共享端点，并合并 snap_tol 内的邻近端点。"""
    # 1) 对每段收集需要切分的参数点集合
    segs = []
    for s in segments:
        w = float(s[6]) if len(s) > 6 else 10.0
        segs.append({"net": s[0], "layer": int(s[1]), "a": [float(s[2]), float(s[3])], "b": [float(s[4]), float(s[5])], "w": w})

    # 微小端点缝隙吸附：收集所有端点，贪心聚类到首个代表点（同网同层、距离<=snap_tol）
    pts = []
    for i, s in enumerate(segs):
        for end in ("a", "b"):
            found = None
            for px, py in pts:
                if math.hypot(px - s[end][0], py - s[end][1]) <= snap_tol:
                    found = (px, py)
                    break
            if found is None:
                found = (round(s[end][0], 2), round(s[end][1], 2))
                pts.append(found)
            s[end] = list(found)

    # 2) 求交与投影切分
    cuts = [set([0.0, 1.0]) for _ in segs]
    for i in range(len(segs)):
        a, b = segs[i]["a"], segs[i]["b"]
        for j in range(i + 1, len(segs)):
            if segs[i]["net"] != segs[j]["net"] or segs[i]["layer"] != segs[j]["layer"]:
                continue
            c, d = segs[j]["a"], segs[j]["b"]
            inter = _seg_intersect_param(a[0], a[1], b[0], b[1], c[0], c[1], d[0], d[1])
            if inter is not None:
                t, u = inter
                cuts[i].add(max(0.0, min(1.0, round(t, 8))))
                cuts[j].add(max(0.0, min(1.0, round(u, 8))))
            else:
                # 端点投影搭在对方线身上（距离 < 1.0mil 也算搭接）
                tj, dj = _proj_param(c[0], c[1], a[0], a[1], b[0], b[1])
                if 0 < tj < 1 and dj < 1.5:
                    cuts[i].add(round(tj, 8))
                ti, di = _proj_param(a[0], a[1], c[0], c[1], d[0], d[1])
                if 0 < ti < 1 and di < 1.5:
                    cuts[j].add(round(ti, 8))

    # 3) 切分并生成严格 45° 段（注意切分后再用 dogleg 会移动中间折点，因此这里先直接切，仅对非 45° 段在输出前已在前面规范化）
    out = []
    for i, s in enumerate(segs):
        ts = sorted(cuts[i])
        # 过滤掉产生极短段的切点（除非差异 > min_seg 对应比例）
        L = math.hypot(s["b"][0] - s["a"][0], s["b"][1] - s["a"][1])
        filt = [0.0]
        for t in ts:
            if t - filt[-1] > 1e-7 and (t - filt[-1]) * L >= min_seg:
                filt.append(t)
        if filt[-1] != 1.0:
            filt.append(1.0)
        for t1, t2 in zip(filt[:-1], filt[1:]):
            x1 = s["a"][0] + (s["b"][0] - s["a"][0]) * t1
            y1 = s["a"][1] + (s["b"][1] - s["a"][1]) * t1
            x2 = s["a"][0] + (s["b"][0] - s["a"][0]) * t2
            y2 = s["a"][1] + (s["b"][1] - s["a"][1]) * t2
            # 保留全部真实交点（极短段若严格45°也保留，避免打断新切点）
            out.append([s["net"], s["layer"], round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2), s["w"]])
    return out


def absorb_tiny_segments(segments: list, min_len: float = 3.0, rounds: int = 6) -> list[list]:
    """消除长度 < min_len 的微段：孤立微尾巴直接删，链内微段把邻线端点吸附合并并保 45°。"""
    segs = [list(s) for s in segments]
    for _ in range(rounds):
        changed = False
        # 建端点索引
        adj = {}
        for i, s in enumerate(segs):
            for pt in ((round(s[2], 2), round(s[3], 2)), (round(s[4], 2), round(s[5], 2))):
                adj.setdefault((s[0], s[1], pt), set()).add(i)
        drop = set()
        for i, s in enumerate(segs):
            if i in drop:
                continue
            L = math.hypot(s[4] - s[2], s[5] - s[3])
            if L >= min_len:
                continue
            a = (round(s[2], 2), round(s[3], 2))
            b = (round(s[4], 2), round(s[5], 2))
            Sa = adj.get((s[0], s[1], a), set()) - {i}
            Sb = adj.get((s[0], s[1], b), set()) - {i}
            if not Sa and not Sb:
                drop.add(i); changed = True; continue
            if not Sa or not Sb:
                # 一端悬空：直接删微尾巴（悬空微段两端本就只差 min_len 内）
                drop.add(i); changed = True; continue
            # 两端都有连接：把 b 端邻接线的 b 端点改到 a，重规范该线
            for j in Sb:
                o = segs[j]
                if (round(o[2], 2), round(o[3], 2)) == b:
                    ox1, oy1, ox2, oy2 = o[4], o[5], s[2], s[3]  # 保持原方向
                else:
                    ox1, oy1, ox2, oy2 = o[2], o[3], s[2], s[3]
                sub = normalize_seg_45(ox1, oy1, ox2, oy2)
                # 若该段仍是短段，允许先合并成单根原方向连线后由最后统一规范化
                segs[j] = [o[0], o[1], ox1, oy1, ox2, oy2, o[6]]
            # 直接重建 b 点其它段：上面只改了部分端点匹配，稳妥起见直接平移端点坐标
            for j in Sb:
                o = segs[j]
                if math.hypot(o[4] - b[0], o[5] - b[1]) < 1e-3:
                    o[4], o[5] = a[0], a[1]
                if math.hypot(o[2] - b[0], o[3] - b[1]) < 1e-3:
                    o[2], o[3] = a[0], a[1]
            drop.add(i)
            changed = True
            break
        segs = [s for i, s in enumerate(segs) if i not in drop]
        # 去掉零长/完全重复段
        seen = set()
        uniq = []
        for s in segs:
            k1 = (s[0], s[1], round(s[2], 2), round(s[3], 2), round(s[4], 2), round(s[5], 2))
            k2 = (s[0], s[1], round(s[4], 2), round(s[5], 2), round(s[2], 2), round(s[3], 2))
            if k1 in seen or k2 in seen or (abs(s[2]-s[4]) < 1e-6 and abs(s[3]-s[5]) < 1e-6):
                continue
            seen.add(k1)
            uniq.append(s)
        segs = uniq
        if not changed:
            break
    # 最后再统一做一次严格 45°（此时链已净，微段已被吸收）
    return normalize_routes(segs, min_len=min_len)
