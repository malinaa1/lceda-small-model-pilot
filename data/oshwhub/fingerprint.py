"""成品板"布线指纹"计算：把工程师手感变成可量化、可回归的指标。

输入：epro.pcb_geometry() 的几何字典（mil）
输出：一条 fingerprint 记录（可直接进 jsonl 训练/统计基底）

关键指标（对应"像不像工程师做的"）：
  track_angle_ok_ratio   0/45/90/135 度合规率（贪吃蛇最直接的证据）
  turn_density           每 1000mil 走线长度有多少个转角（越大越碎）
  avg_seg_len            平均单段长度（工程师走长直线）
  via_density            每平方英寸过孔数（换层是否节制）
  route_density          每平方英寸走线长度（板子拥挤度）
  width_p10/p50/p90      线宽分布（电源/信号分档的痕迹）
  pour_layers/pour_nets  铺铜层数与 GND 处理方式
"""
import json
import math
from collections import Counter, defaultdict


def _ang_deg(dx, dy):
    if dx == 0 and dy == 0:
        return None
    a = math.degrees(math.atan2(dy, dx)) % 360.0
    return a


def _ang_class(a):
    """归到 0/45/90/135 四档，容差 3 度"""
    if a is None:
        return "zero"
    for k in (0, 45, 90, 135, 180, 225, 270, 315):
        if abs(((a - k + 180) % 360) - 180) <= 3:
            return "ok"
    return "bad"


def _pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return round(s[i], 2)


def fingerprint(g, board_bbox=None, meta=None):
    tracks, vias, pours = g["tracks"], g["vias"], g["pours"]
    comps = g["components"]

    # --- 板子尺寸 ---
    pts = []
    for t in tracks:
        pts += [(t["x0"], t["y0"]), (t["x1"], t["y1"])]
    for v in vias:
        pts.append((v["x"], v["y"]))
    for c in comps:
        pts.append((c["x"], c["y"]))
    xs = [p[0] for p in pts] or [0]
    ys = [p[1] for p in pts] or [0]
    bbox = board_bbox or (min(xs), min(ys), max(xs), max(ys))
    w_mil = bbox[2] - bbox[0]
    h_mil = bbox[3] - bbox[1]
    area_in2 = (w_mil * h_mil) / 1e6 if w_mil > 0 and h_mil > 0 else 0.0

    # --- 走线 ---
    total_len = 0.0
    ang_ok = ang_bad = 0
    seg_lens = []
    widths = []
    layer_len = defaultdict(float)
    net_len = defaultdict(float)
    net_widths = defaultdict(list)
    for t in tracks:
        dx = (t["x1"] or 0) - (t["x0"] or 0)
        dy = (t["y1"] or 0) - (t["y0"] or 0)
        L = math.hypot(dx, dy)
        total_len += L
        if L > 0:
            seg_lens.append(L)
        cls = _ang_class(_ang_deg(dx, dy))
        if cls == "ok":
            ang_ok += 1
        elif cls == "bad":
            ang_bad += 1
        if t["w"]:
            widths.append(float(t["w"]))
            net_widths[t["net"]].append(float(t["w"]))
        layer_len[t["layer"]] += L
        net_len[t["net"]] += L

    # 转角：同一网络上端点相接的两段之间的夹角不为 0（即换方向）计一次
    turns = 0
    bynet = defaultdict(list)
    for t in tracks:
        bynet[t["net"]].append(t)
    for net, ts in bynet.items():
        ends = defaultdict(list)
        for t in ts:
            ends[(round(t["x0"], 1), round(t["y0"], 1))].append((t["x1"], t["y1"]))
            ends[(round(t["x1"], 1), round(t["y1"], 1))].append((t["x0"], t["y0"]))
        for k, outs in ends.items():
            if len(outs) >= 2:
                a1 = math.degrees(math.atan2(outs[0][1] - k[1], outs[0][0] - k[0]))
                for o in outs[1:]:
                    a2 = math.degrees(math.atan2(o[1] - k[1], o[0] - k[0]))
                    if abs(((a1 - a2 + 180) % 360) - 180) > 5:
                        turns += 1
                        break
    # 落单端点（悬空头）也是碎线的证据
    dangling = 0
    for net, ts in bynet.items():
        ends = Counter()
        for t in ts:
            ends[(round(t["x0"], 1), round(t["y0"], 1))] += 1
            ends[(round(t["x1"], 1), round(t["y1"], 1))] += 1
        for k, c in ends.items():
            if c == 1:
                dangling += 1

    # --- 过孔 ---
    via_per_net = Counter(v["net"] for v in vias)
    holes = [v["hole"] for v in vias if v["hole"]]

    # --- 铺铜 ---
    pour_layers = sorted({p["layer"] for p in pours})
    pour_nets = sorted({p["net"] for p in pours})
    poured_area = 0.0
    for p in pours:
        pp = p["pts"]
        if len(pp) >= 3:
            xs2 = [q[0] for q in pp]
            ys2 = [q[1] for q in pp]
            poured_area += max(0.0, (max(xs2) - min(xs2)) * (max(ys2) - min(ys2)))

    rec = {
        "meta": meta or {},
        "board": {
            "w_mil": round(w_mil, 1), "h_mil": round(h_mil, 1),
            "w_mm": round(w_mil * 0.0254, 2), "h_mm": round(h_mil * 0.0254, 2),
            "area_in2": round(area_in2, 2),
        },
        "counts": {
            "components": len(comps),
            "tracks": len(tracks),
            "vias": len(vias),
            "nets_routed": len(bynet),
            "pours": len(pours),
            "poured_fills": g.get("poured", 0),
        },
        "routing": {
            "total_len_mil": round(total_len, 1),
            "route_density_mil_per_in2": round(total_len / area_in2, 1) if area_in2 else None,
            "angle_ok_ratio": round(ang_ok / max(1, ang_ok + ang_bad), 4),
            "angle_bad": ang_bad,
            "segments": len(seg_lens),
            "avg_seg_len": round(sum(seg_lens) / len(seg_lens), 1) if seg_lens else None,
            "seg_len_p50": _pct(seg_lens, 0.5),
            "turns": turns,
            "turn_density_per_1k": round(turns * 1000.0 / total_len, 3) if total_len else None,
            "dangling_ends": dangling,
            "layers_used": len([k for k, v in layer_len.items() if v > 0]),
            "len_by_layer": {str(k): round(v, 1) for k, v in sorted(layer_len.items(), key=lambda kv: -kv[1])[:8]},
        },
        "widths": {
            "p10": _pct(widths, 0.1), "p50": _pct(widths, 0.5), "p90": _pct(widths, 0.9),
            "distinct": len(set(widths)),
        },
        "vias": {
            "density_per_in2": round(len(vias) / area_in2, 1) if area_in2 else None,
            "per_net_top": dict(via_per_net.most_common(5)),
            "hole_p50": _pct(holes, 0.5),
        },
        "pours": {
            "layers": pour_layers, "nets": pour_nets,
            "count": len(pours),
            # 多个铺铜的 bbox 会重复相加，这里截到 1.0 表示"铺满整板"
            "bbox_coverage": min(1.0, round(poured_area / (w_mil * h_mil), 3)) if w_mil and h_mil else None,
        },
        "place": {
            "top": sum(1 for c in comps if str(c["layer"]) in ("1", "TOP")),
            "bottom": sum(1 for c in comps if str(c["layer"]) in ("2", "BOTTOM")),
            "angles": dict(Counter(c["angle"] for c in comps).most_common(6)),
        },
        "net_len_top": {k: round(v, 1) for k, v in sorted(net_len.items(), key=lambda kv: -kv[1])[:6]},
    }
    return rec


def from_epro2(path, meta=None):
    import epro
    proj, epru = epro.open_epro2(path)
    docs = epro.load_epru(epru)
    pcbs = epro.pcb_docs(docs)
    if not pcbs:
        raise ValueError("没有 PCB 文档")
    d = pcbs[0]
    g = epro.pcb_geometry(d)
    m = dict(meta or {})
    m.setdefault("pcb_uuid", d["meta"].get("uuid"))
    m.setdefault("source", path)
    return fingerprint(g, meta=m)


if __name__ == "__main__":
    import sys
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    for p in sys.argv[1:]:
        print(json.dumps(from_epro2(p), ensure_ascii=False, indent=1))
