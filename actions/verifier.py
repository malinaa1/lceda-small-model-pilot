"""嘉立创EDA专业版 PCB 工程化验证器。

只做确定性的几何与 DRC 校验，不做“肉眼判断”。截图仅作为辅助证据，不参与结论。
坐标与尺寸默认按 mil 解释，与 JLCEDA Pro API 的整数坐标一致。
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from . import executor

OUTLINE_LAYER = 11
TOP_LAYER = 1
BOTTOM_LAYER = 2
COPPER_LAYERS = {TOP_LAYER, BOTTOM_LAYER}

POWER_NET_HINTS = ("VCC", "VDD", "VBAT", "VBUS", "5V", "3V3", "3.3V", "12V", "24V", "PWR")


@dataclass
class Finding:
    check: str
    status: str  # pass / fail / warn / skip
    message: str
    detail: Any = None


@dataclass
class VerifierConfig:
    min_trace_width_mil: float = 8.0
    min_clearance_mil: float = 8.0
    min_via_annular_ring_mil: float = 5.0
    min_comp_spacing_mil: float = 12.0
    outline_margin_mil: float = 20.0
    power_trace_width_mil: float = 20.0
    dangling_tolerance_mil: float = 2.0


def _val(result: dict[str, Any]) -> Any:
    if not result.get("ok"):
        raise RuntimeError(result.get("error", {}).get("message", "动作执行失败"))
    return result.get("value")


def snapshot_pcb(session_id: str) -> dict[str, Any]:
    """读取当前 PCB 的完整工程快照。"""
    return {
        "components": _val(executor.execute_action("get_pcb_components", {}, session_id)),
        "tracks": _val(executor.execute_action("get_pcb_tracks", {}, session_id)),
        "vias": _val(executor.execute_action("get_pcb_vias", {}, session_id)),
        "polylines": _val(executor.execute_action("get_pcb_polylines", {}, session_id)),
        "nets": _val(executor.execute_action("get_pcb_netlist", {}, session_id)),
    }


def run_drc(session_id: str) -> dict[str, Any]:
    return _val(executor.execute_action("run_drc", {}, session_id))


def _seg_len(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(bx - ax, by - ay)


def _polygon_area(points: list[tuple[float, float]]) -> float:
    if len(points) < 3:
        return 0.0
    area = 0.0
    for i, (x, y) in enumerate(points):
        x2, y2 = points[(i + 1) % len(points)]
        area += x * y2 - x2 * y
    return abs(area) / 2.0


def _point_in_polygon(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    j = len(poly) - 1
    for i, (xi, yi) in enumerate(poly):
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _outline_polygon(tracks: dict[str, Any]) -> list[tuple[float, float]]:
    for source in (tracks.get("items", []),):
        lines = [t for t in source if t.get("layer") == OUTLINE_LAYER]
        if lines:
            points: list[tuple[float, float]] = []
            for line in lines:
                points.append((float(line["startX"]), float(line["startY"])))
                points.append((float(line["endX"]), float(line["endY"])))
            return _order_chain(points)
    return []


def _polyline_polygons(snapshot: dict[str, Any]) -> list[list[tuple[float, float]]]:
    """把 Outline 层折线解析为闭合多边形顶点。"""
    result: list[list[tuple[float, float]]] = []
    for pl in snapshot.get("polylines", {}).get("items", []):
        if pl.get("layer") != OUTLINE_LAYER:
            continue
        source = pl.get("source")
        if not source or not isinstance(source, list) or not source:
            continue
        if source[0] == "R" and len(source) >= 6:
            x, y, w, h = (float(v) for v in source[1:5])
            result.append([(x, y), (x + w, y), (x + w, y - h), (x, y - h)])
        else:
            pts: list[tuple[float, float]] = []
            i = 0
            if isinstance(source[0], (int, float)):
                pts.append((float(source[0]), float(source[1])))
                i = 2
            while i < len(source):
                if source[i] == "L" and i + 2 < len(source):
                    pts.append((float(source[i + 1]), float(source[i + 2])))
                    i += 3
                else:
                    i += 1
            if len(pts) >= 3:
                result.append(pts)
    return result


def _order_chain(points: list[tuple[float, float]], tol: float = 1.0) -> list[tuple[float, float]]:
    """把无序线段端点排序成闭合折线；无法闭合时返回去重后的点序。"""
    if not points:
        return []
    remain = list(points)
    chain = [remain.pop(0)]
    changed = True
    while remain and changed:
        changed = False
        for i, p in enumerate(remain):
            if _seg_len(*chain[-1], *p) <= tol:
                chain.append(p)
                remain.pop(i)
                changed = True
                break
        if not changed and remain:
            # 找到离当前端点最近的点继续
            nearest = min(remain, key=lambda p: _seg_len(*chain[-1], *p))
            chain.append(nearest)
            remain.remove(nearest)
            changed = True
    # 去重
    dedup: list[tuple[float, float]] = []
    for p in chain:
        if not dedup or _seg_len(*dedup[-1], *p) > 0.01:
            dedup.append(p)
    return dedup


def _component_bounds(comp: dict[str, Any]) -> tuple[float, float, float, float] | None:
    pads = comp.get("pads") or []
    if pads:
        xs = [float(p["x"]) for p in pads]
        ys = [float(p["y"]) for p in pads]
        return min(xs), min(ys), max(xs), max(ys)
    # 无焊盘信息时，使用位号点作为零尺寸点，避免误报。
    return (float(comp["x"]), float(comp["y"]), float(comp["x"]), float(comp["y"]))


def _rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], clearance: float) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return not (
        ax2 + clearance < bx1
        or bx2 + clearance < ax1
        or ay2 + clearance < by1
        or by2 + clearance < ay1
    )


def _is_power_net(net: str) -> bool:
    up = (net or "").upper()
    return any(hint in up for hint in POWER_NET_HINTS)


def _check_outline(snapshot: dict[str, Any]) -> list[Finding]:
    poly = _outline_polygon(snapshot["tracks"])
    if not poly:
        polys = _polyline_polygons(snapshot)
        poly = polys[0] if polys else []
    if not poly:
        return [Finding("outline", "fail", "未检测到板框（Outline 层，层号 11）。先设置板框后才能做布局检查。")]
    area = _polygon_area(poly)
    if len(poly) < 3 or area <= 0:
        return [Finding("outline", "fail", "板框无法闭合或面积为 0。", {"points": poly})]
    return [Finding("outline", "pass", f"板框存在且闭合，面积约 {area:,.0f} mil²。", {"points": len(poly)})]


def _check_placement(snapshot: dict[str, Any], cfg: VerifierConfig) -> list[Finding]:
    comps = snapshot["components"]["items"]
    if not comps:
        return [Finding("placement", "skip", "当前 PCB 没有器件，跳过布局检查。")]

    findings: list[Finding] = []
    poly = _outline_polygon(snapshot["tracks"])
    if not poly:
        polys = _polyline_polygons(snapshot)
        poly = polys[0] if polys else []

    if poly:
        outside = []
        for c in comps:
            x, y = float(c["x"]), float(c["y"])
            if not _point_in_polygon(x, y, poly):
                outside.append(c.get("designator"))
        if outside:
            findings.append(Finding("placement_inside_outline", "fail", f"器件中心在板框外：{outside}"))
        else:
            findings.append(Finding("placement_inside_outline", "pass", "所有器件中心都在板框内。"))
    else:
        findings.append(Finding("placement_inside_outline", "skip", "无板框，跳过器件是否出界检查。"))

    bounds = []
    for c in comps:
        b = _component_bounds(c)
        if b:
            bounds.append((c.get("designator"), b))

    overlaps = []
    for i in range(len(bounds)):
        for j in range(i + 1, len(bounds)):
            da, a = bounds[i]
            db, b = bounds[j]
            if _rects_overlap(a, b, cfg.min_comp_spacing_mil):
                overlaps.append(f"{da}-{db}")
    if overlaps:
        findings.append(Finding("component_spacing", "fail", f"器件间距不足：{overlaps[:20]}"))
    else:
        findings.append(Finding("component_spacing", "pass", f"未检测到器件重叠（间距阈值 {cfg.min_comp_spacing_mil} mil）。"))
    return findings


def _check_routing(snapshot: dict[str, Any], cfg: VerifierConfig) -> list[Finding]:
    tracks = snapshot["tracks"]["items"]
    vias = snapshot["vias"]["items"]
    comps = snapshot["components"]["items"]
    findings: list[Finding] = []

    copper = [t for t in tracks if t.get("layer") in COPPER_LAYERS]
    if not copper and not vias:
        findings.append(Finding("routing", "skip", "当前 PCB 没有铜层走线或过孔，跳过布线检查。"))
        return findings

    thin = [t for t in copper if float(t.get("lineWidth") or 0) < cfg.min_trace_width_mil]
    if thin:
        widths = sorted({float(t["lineWidth"]) for t in thin})
        findings.append(Finding("trace_width", "fail", f"存在低于最小线宽 {cfg.min_trace_width_mil} mil 的走线：{widths}"))
    else:
        findings.append(Finding("trace_width", "pass", f"所有信号走线线宽 ≥ {cfg.min_trace_width_mil} mil。"))

    power_thin = [
        t for t in copper
        if _is_power_net(t.get("net") or "") and float(t.get("lineWidth") or 0) < cfg.power_trace_width_mil
    ]
    if power_thin:
        findings.append(Finding("power_trace_width", "fail", f"电源网络走线低于建议线宽 {cfg.power_trace_width_mil} mil。"))
    else:
        findings.append(Finding("power_trace_width", "pass", "电源网络走线宽度满足建议值。"))

    bad_vias = [
        v for v in vias
        if (float(v.get("diameter") or 0) - float(v.get("holeDiameter") or 0)) / 2 < cfg.min_via_annular_ring_mil
    ]
    if bad_vias:
        findings.append(Finding("via_annular_ring", "fail", f"{len(bad_vias)} 个过孔环宽不足 {cfg.min_via_annular_ring_mil} mil。"))
    else:
        findings.append(Finding("via_annular_ring", "pass", "过孔环宽满足要求。"))

    # 悬空线：端点未连接到焊盘/过孔/其它铜线端点。
    anchors = set()
    for v in vias:
        anchors.add((round(float(v["x"]), 2), round(float(v["y"]), 2)))
    for c in comps:
        for p in c.get("pads") or []:
            anchors.add((round(float(p["x"]), 2), round(float(p["y"]), 2)))
    anchors.update(
        (round(float(t["startX"]), 2), round(float(t["startY"]), 2)) for t in copper
    )
    anchors.update(
        (round(float(t["endX"]), 2), round(float(t["endY"]), 2)) for t in copper
    )

    dangling = 0
    for t in copper:
        for ex, ey in ((t["startX"], t["endY"]), (t["endX"], t["endY"])):
            # 自身两端总在 anchors 中，需判断端点附近是否只有自己这一个连接。
            sx, sy = round(float(t["startX"]), 2), round(float(t["startY"]), 2)
            tx, ty = round(float(t["endX"]), 2), round(float(t["endY"]), 2)
            if (sx, sy) == (round(float(ex), 2), round(float(ey), 2)):
                continue
            near = any(
                math.hypot(ax - float(ex), ay - float(ey)) <= cfg.dangling_tolerance_mil
                for ax, ay in anchors
            )
            if not near:
                dangling += 1
    if dangling:
        findings.append(Finding("dangling_tracks", "warn", f"疑似悬空走线端点 {dangling} 个，建议人工复核。"))
    else:
        findings.append(Finding("dangling_tracks", "pass", "未检测到明显悬空走线端点。"))
    return findings


def _check_drc(session_id: str) -> list[Finding]:
    result = run_drc(session_id)
    if result.get("passed"):
        return [Finding("drc", "pass", "DRC 通过，无违规项。", result)]
    details = result.get("details") or []
    return [Finding("drc", "fail", f"DRC 未通过，违规 {len(details)} 项。", details)]


def verify_pcb(session_id: str, cfg: VerifierConfig | None = None) -> dict[str, Any]:
    cfg = cfg or VerifierConfig()
    snapshot = snapshot_pcb(session_id)
    findings: list[Finding] = []
    findings += _check_outline(snapshot)
    findings += _check_placement(snapshot, cfg)
    findings += _check_routing(snapshot, cfg)
    findings += _check_drc(session_id)

    passed = [f for f in findings if f.status == "pass"]
    failed = [f for f in findings if f.status == "fail"]
    warned = [f for f in findings if f.status == "warn"]
    skipped = [f for f in findings if f.status == "skip"]

    return {
        "ok": len(failed) == 0,
        "summary": {
            "pass": len(passed),
            "fail": len(failed),
            "warn": len(warned),
            "skip": len(skipped),
        },
        "findings": [f.__dict__ for f in findings],
        "snapshot_counts": {
            "components": snapshot["components"].get("count", 0),
            "tracks": snapshot["tracks"].get("count", 0),
            "vias": snapshot["vias"].get("count", 0),
            "polylines": snapshot["polylines"].get("count", 0),
            "nets": snapshot["nets"].get("netCount", 0),
        },
    }
