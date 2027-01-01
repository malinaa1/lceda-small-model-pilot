"""嘉立创EDA专业版原理图工程化验证器（M1.5 补齐五闸门）。

五闸门对应 PLAN_V2 §5：器件重叠、越出图框、悬空引脚、DRC、画法检查。
所有结论均来自 API 回读：图框尺寸取自图页图元的 otherProperty（Width/Height），
器件包围盒取自引脚几何 bodyBBox，悬空引脚取自 JLCEDA 网表 pinInfoMap.net 是否为空，
DRC 取自官方 eda.sch_Drc.check。截图不参与结论。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from . import executor
from .verifier import Finding


@dataclass
class SchVerifierConfig:
    # 图框内边距，单位 10mil（40 = 400mil，避开图框粗细线与分区刻度）。
    frame_margin: float = 40.0
    # 器件包围盒间距阈值，单位 10mil。
    min_comp_spacing: float = 5.0
    # 允许悬空的引脚（刻意 NC），格式 "R1.3"。
    allowed_nc_pins: list[str] | None = None
    # 引脚坐标与导线端点的贴合容差，单位 10mil。
    pin_touch_tol: float = 1.0


def _val(result: dict[str, Any]) -> Any:
    if not result.get("ok"):
        raise RuntimeError(result.get("error", {}).get("message", "动作执行失败"))
    return result.get("value")


def snapshot_schematic(session_id: str) -> dict[str, Any]:
    return {
        "components": _val(executor.execute_action("get_schematic_components", {}, session_id)),
        "pins": _val(executor.execute_action("get_schematic_component_pins", {}, session_id)),
        "wires": _val(executor.execute_action("get_schematic_wires", {}, session_id)),
        "netlist": _val(executor.execute_action("read_schematic_netlist", {}, session_id)),
    }


def _frame_from_sheet(components: dict[str, Any]) -> dict[str, Any] | None:
    """从图页图元的 otherProperty 读取真实图框尺寸。"""
    for item in components.get("items", []):
        if item.get("componentType") != "sheet":
            continue
        props = item.get("props") or {}
        try:
            width = float(props.get("Width"))
            height = float(props.get("Height"))
        except (TypeError, ValueError):
            return None
        return {
            "x": float(item.get("x") or 0),
            "y": float(item.get("y") or 0),
            "width": width,
            "height": height,
            "page_size": props.get("Size") or props.get("Page Size"),
        }
    return None


def _symbol_bbox(item: dict[str, Any]) -> tuple[float, float, float, float] | None:
    pins = item.get("pins") or []
    xs: list[float] = []
    ys: list[float] = []
    for p in pins:
        try:
            xs.append(float(p["x"]))
            ys.append(float(p["y"]))
        except (KeyError, TypeError, ValueError):
            continue
        bbox = p.get("bodyBBox") or {}
        try:
            xs.extend([float(bbox["minX"]), float(bbox["maxX"])])
            ys.extend([float(bbox["minY"]), float(bbox["maxY"])])
        except (KeyError, TypeError, ValueError):
            pass
    if not xs or not ys:
        try:
            x = float(item["x"])
            y = float(item["y"])
        except (KeyError, TypeError, ValueError):
            return None
        return (x, y, x, y)
    return (min(xs), min(ys), max(xs), max(ys))


def _rects_overlap(a, b, gap: float) -> bool:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    return not (ax2 + gap < bx1 or bx2 + gap < ax1 or ay2 + gap < by1 or by2 + gap < ay1)


def _netlist_pins(netlist_value: dict[str, Any]) -> list[dict[str, Any]]:
    raw = netlist_value.get("netlist")
    if not isinstance(raw, str):
        return []
    try:
        data = json.loads(raw)
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for _uid, comp in (data.get("components") or {}).items():
        designator = (comp.get("props") or {}).get("Designator")
        for number, info in (comp.get("pinInfoMap") or {}).items():
            out.append(
                {
                    "designator": designator,
                    "pinNumber": str(number),
                    "pinName": info.get("name"),
                    "net": (info.get("net") or "").strip(),
                }
            )
    return out


def _wire_segments(wires: dict[str, Any]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """把回读的导线解析成段列表。

    实测结论（L2 LDO / L2_05 单干线）：
      - 同一网络多次 create 会合并进同一个图元，`line` 变成**段列表**（每 4 个数一段）；
      - 只画过一次的单条折线却是**点序列**（例如 5 个点 10 个数）。
    两种格式混在一起，所以长度不总是 4 的倍数：
      26 个数 = 6 段 + 1 个孤立点（connect_bus 的干线+支路合并后）
      10 个数 = 2 段 + 2 个尾点（单条 Z 形折线被当成段存了前两段）
    处理：先按 4 数切段；剩余点数 ≥2 个时，从最后一段终点开始按点序列连折线。
    早期版本对 26 个数走"整体点序列"兜底，于是把 (320,400)->(290,180) 这种
    跳线误判成斜线（画布上其实是正交的），属于解析假阳性。
    """
    segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    for w in wires.get("items", []):
        line = w.get("line") or []
        try:
            vals = [float(x) for x in line]
        except (TypeError, ValueError):
            continue
        if len(vals) < 4:
            continue
        full = len(vals) // 4
        for i in range(full):
            segs.append(((vals[4 * i], vals[4 * i + 1]), (vals[4 * i + 2], vals[4 * i + 3])))
        tail = vals[4 * full:]
        if len(tail) >= 4:
            # 尾部还能再成段（长度不是 4 倍数但剩余 ≥4）：继续按点连
            prev = (vals[4 * full - 2], vals[4 * full - 1])
            for i in range(0, len(tail) - 1, 2):
                pt = (tail[i], tail[i + 1])
                segs.append((prev, pt))
                prev = pt
    return segs


def _wire_points(wires: dict[str, Any]) -> list[tuple[float, float]]:
    pts: list[tuple[float, float]] = []
    for a, b in _wire_segments(wires):
        pts.append(a)
        pts.append(b)
    return pts


def _check_frame(components: dict[str, Any], cfg: SchVerifierConfig) -> list[Finding]:
    frame = _frame_from_sheet(components)
    if not frame:
        return [
            Finding(
                "sch_frame",
                "fail",
                "未能在图页图元上读到 Width/Height，无法判定图框边界。",
            )
        ]
    return [
        Finding(
            "sch_frame",
            "pass",
            f"图框读取成功：{frame['page_size']} {frame['width']:.0f}×{frame['height']:.0f}（单位 10mil），原点 ({frame['x']:.0f},{frame['y']:.0f})。",
            frame,
        )
    ]


def _check_inside_frame(components: dict[str, Any], cfg: SchVerifierConfig) -> list[Finding]:
    frame = _frame_from_sheet(components)
    if not frame:
        return [Finding("sch_inside_frame", "fail", "无图框尺寸，跳过判定视为失败。")]
    m = cfg.frame_margin
    left, top = frame["x"] + m, frame["y"] + m
    right, bottom = frame["x"] + frame["width"] - m, frame["y"] + frame["height"] - m
    outside: list[str] = []
    checked = 0
    for item in components.get("items", []):
        if item.get("componentType") == "sheet":
            continue
        bbox = _symbol_bbox(item)
        if not bbox:
            continue
        checked += 1
        x1, y1, x2, y2 = bbox
        if x1 < left or x2 > right or y1 < top or y2 > bottom:
            outside.append(item.get("designator") or item.get("primitiveId"))
    if not checked:
        return [Finding("sch_inside_frame", "skip", "原理图没有器件，跳过越框检查。")]
    if outside:
        return [
            Finding(
                "sch_inside_frame",
                "fail",
                f"器件越出图框（留边 {m:.0f}）：{outside}；可用范围 x∈[{left:.0f},{right:.0f}] y∈[{top:.0f},{bottom:.0f}]",
            )
        ]
    return [
        Finding(
            "sch_inside_frame",
            "pass",
            f"{checked} 个器件全部在图框内（可用范围 x∈[{left:.0f},{right:.0f}] y∈[{top:.0f},{bottom:.0f}]）。",
        )
    ]


def _check_overlap(pins_snapshot: dict[str, Any], cfg: SchVerifierConfig) -> list[Finding]:
    boxes: list[tuple[str, tuple[float, float, float, float]]] = []
    for item in pins_snapshot.get("items", []):
        if item.get("componentType") == "sheet" or not item.get("designator"):
            continue
        bbox = _symbol_bbox(item)
        if bbox:
            boxes.append((item["designator"], bbox))
    if len(boxes) < 2:
        return [Finding("sch_component_overlap", "skip", "器件少于 2 个，跳过重叠检查。")]
    overlaps = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            da, a = boxes[i]
            db, b = boxes[j]
            if _rects_overlap(a, b, cfg.min_comp_spacing):
                overlaps.append(f"{da}-{db}")
    if overlaps:
        return [Finding("sch_component_overlap", "fail", f"器件本体包围盒重叠或间距不足：{overlaps}")]
    return [
        Finding(
            "sch_component_overlap",
            "pass",
            f"未检测到器件重叠（间距阈值 {cfg.min_comp_spacing:.0f}，共 {len(boxes)} 个器件）。",
        )
    ]


def _check_dangling_pins(
    pins_snapshot: dict[str, Any],
    wires: dict[str, Any],
    netlist: dict[str, Any],
    cfg: SchVerifierConfig,
) -> list[Finding]:
    pins = _netlist_pins(netlist)
    if not pins:
        return [Finding("sch_dangling_pins", "skip", "网表里没有器件引脚，跳过悬空引脚检查。")]

    allowed = set(cfg.allowed_nc_pins or [])
    wire_pts = _wire_points(wires)
    geom: dict[str, tuple[float, float]] = {}
    for item in pins_snapshot.get("items", []):
        d = item.get("designator")
        for p in item.get("pins") or []:
            try:
                geom[f"{d}.{p.get('pinNumber')}"] = (float(p["x"]), float(p["y"]))
            except (KeyError, TypeError, ValueError):
                continue

    dangling: list[str] = []
    for pin in pins:
        key = f"{pin['designator']}.{pin['pinNumber']}"
        if pin["net"]:
            continue
        if key in allowed:
            continue
        xy = geom.get(key)
        touched = False
        if xy:
            touched = any(
                abs(xy[0] - px) <= cfg.pin_touch_tol and abs(xy[1] - py) <= cfg.pin_touch_tol
                for px, py in wire_pts
            )
        # 网表无网络且几何上也无导线端点贴合，判定悬空。
        if not touched:
            dangling.append(key)
    if dangling:
        return [
            Finding(
                "sch_dangling_pins",
                "fail",
                f"悬空引脚（网表无网络且无导线贴合）：{dangling}",
            )
        ]
    return [Finding("sch_dangling_pins", "pass", f"{len(pins)} 个引脚均有网络或已在允许 NC 列表内。")]


def _check_drawing_style(wires: dict[str, Any], cfg: SchVerifierConfig) -> list[Finding]:
    """画法检查（子集）：导线必须正交，且不得出现斜线。

    `line` 按段列表解析（每 4 个数一段），见 `_wire_segments` 的实测说明；
    段方向可能被 EDA 打乱，不影响正交判定。
    """
    diagonal: list[str] = []
    seg_total = 0
    for w in wires.get("items", []):
        line = w.get("line") or []
        try:
            vals = [float(x) for x in line]
        except (TypeError, ValueError):
            continue
        segs = []
        if len(vals) >= 4 and len(vals) % 4 == 0:
            segs = [((vals[i], vals[i + 1]), (vals[i + 2], vals[i + 3])) for i in range(0, len(vals), 4)]
        elif len(vals) >= 4 and len(vals) % 2 == 0:
            pts = [(vals[i], vals[i + 1]) for i in range(0, len(vals), 2)]
            segs = list(zip(pts, pts[1:]))
        for a, b in segs:
            if abs(a[0] - b[0]) < 0.01 and abs(a[1] - b[1]) < 0.01:
                continue  # 零长度段
            seg_total += 1
            if abs(a[0] - b[0]) > 0.01 and abs(a[1] - b[1]) > 0.01:
                diagonal.append(w.get("primitiveId"))
    if seg_total == 0:
        return [Finding("sch_drawing_style", "skip", "没有导线，跳过画法检查。")]
    if diagonal:
        return [
            Finding("sch_drawing_style", "fail", f"存在斜线导线（必须横平竖直）：{sorted(set(diagonal))}")
        ]
    return [Finding("sch_drawing_style", "pass", f"{seg_total} 段导线均为正交走线。")]


def _check_drc(session_id: str) -> list[Finding]:
    """官方原理图 DRC，按违规类型拆成两个结论。

    实测结论（8 组对照实验，见 docs/schematic_drc_findings.md）：
    - CHECKFLOATPIN：真实悬空引脚，必须判 fail。
    - SHOWDANDLING：本版 LCEDA 通过 API 创建的网络标签/电源标识会自带一条
      辅助短线（标签 30 单位引出线、电源标识零长度短线），官方 DRC 把它记为悬空。
      这不是我们的走线悬空，因此单独归为已知工具链问题（warn），并在 message 里
      写明数量，避免把告警当成"已通过"。
    """
    result = _val(executor.execute_action("run_sch_drc", {}, session_id))
    details = result.get("details")
    items = details if isinstance(details, list) else []

    # ATTRMATCHCODE：个别系统库器件记录缺供应商属性（实测 C15127 AO3401A 单放即报），
    # 是属性元数据告警而非电气/连接错误，与 SHOWDANDLING/ONENETNAME 同列为忽略项。
    real_errors = [
        d for d in items if str(d.get("rule")) not in {"SHOWDANDLING", "ONENETNAME", "ATTRMATCHCODE"}
    ]
    dangling = [d for d in items if str(d.get("rule")) == "SHOWDANDLING"]
    dup_name = [d for d in items if str(d.get("rule")) == "ONENETNAME"]

    findings: list[Finding] = []
    if real_errors:
        rules: dict[str, int] = {}
        for d in real_errors:
            rules[str(d.get("rule"))] = rules.get(str(d.get("rule")), 0) + 1
        findings.append(
            Finding("sch_drc_errors", "fail", f"官方原理图 DRC 报错 {len(real_errors)} 项：{rules}", real_errors)
        )
    else:
        findings.append(Finding("sch_drc_errors", "pass", "官方原理图 DRC 无 CHECKFLOATPIN 类错误。"))

    # ONENETNAME 实测都是"同名重复标签"（例如电源符号自带 VIN5V 名字 + 导线也用 VIN5V），
    # 网表经回读校验完全正确，属于画法冗余而不是电气错误，单列 warn。
    if dup_name:
        nets = [str(d.get("net")) for d in dup_name]
        findings.append(
            Finding("sch_drc_duplicate_label", "warn", f"官方 DRC 报 {len(dup_name)} 处同名重复标签：{nets}", nets)
        )
    else:
        findings.append(Finding("sch_drc_duplicate_label", "pass", "官方 DRC 未报同名重复标签。"))

    if dangling:
        ids = [p.get("primitiveId") for d in dangling for p in (d.get("primitives") or [])]
        findings.append(
            Finding(
                "sch_drc_dangling_known_issue",
                "warn",
                f"官方 DRC 报 {len(dangling)} 处悬空，全部为 API 创建的标签/电源标识辅助短线（已知工具链问题，真实悬空见 sch_dangling_pins）。",
                ids,
            )
        )
    else:
        findings.append(Finding("sch_drc_dangling_known_issue", "pass", "官方 DRC 未报悬空。"))
    return findings


def verify_schematic(session_id: str, cfg: SchVerifierConfig | None = None) -> dict[str, Any]:
    cfg = cfg or SchVerifierConfig()
    snapshot = snapshot_schematic(session_id)
    findings: list[Finding] = []
    findings += _check_frame(snapshot["components"], cfg)
    findings += _check_inside_frame(snapshot["components"], cfg)
    findings += _check_overlap(snapshot["pins"], cfg)
    findings += _check_dangling_pins(snapshot["pins"], snapshot["wires"], snapshot["netlist"], cfg)
    findings += _check_drawing_style(snapshot["wires"], cfg)
    findings += _check_drc(session_id)

    counts = {"pass": 0, "fail": 0, "warn": 0, "skip": 0}
    for f in findings:
        counts[f.status] = counts.get(f.status, 0) + 1
    return {
        "ok": counts["fail"] == 0,
        "summary": counts,
        "findings": [f.__dict__ for f in findings],
        "snapshot_counts": {
            "components": snapshot["components"].get("count", 0),
            "wires": snapshot["wires"].get("count", 0),
            "pins": len(_netlist_pins(snapshot["netlist"])),
        },
    }
