"""原理图排版质量检查：把"排版好"变成可量化指标。

六项指标（全部来自真实回读，不猜测）：
  1. outside_sheet   图框外元素数（应为 0）
  2. orphan_label    标签网络在网表里不存在（应为 0）
  3. duplicate_label 同一网络多个标签（复用度问题，>1 记为冗余）
  4. diagonal_wire   非横非竖的导线段数（应为 0）
  5. wire_over_comp  导线穿过其他器件本体（应为 0）
  6. compact_ratio   器件包围盒面积 / 可用图框面积（越小越紧凑，仅作参考）
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SHEET = (40.0, 40.0, 1130.0, 785.0)  # 可用区 x1,y1,x2,y2
MARGIN = 4.0


def collect_wires(session_id: str) -> dict[str, dict[str, Any]]:
    """权威导线几何：必须走 SCH_PrimitiveWire.getAll().getState_Line()。

    实测（H06 v5，2026-12-30）：`getElementsInRegion` 返回的 `e.line`
    会被截断/退化 —— 同一根 VIN 组在 getElementsInRegion 里是 26 个数，
    在 getState_Line 里是 28 个数。按"每 4 个数一段"解析退化数据，
    会解出 (555,700)->(320,760) 这种并不存在的斜段，让 diagonal_wire 假阳性。
    官方文档明确"组内线段恒为水平或垂直"，因此斜段必然是解析错位，不是真实图元。
    """
    code = """
const all = await eda.sch_PrimitiveWire.getAll();
const out = [];
for (const w of all) {
  const line = w.getState_Line() || [];
  const flat = [];
  for (const s of line) {
    if (Array.isArray(s)) { for (const v of s) flat.push(Number(v)); }
    else flat.push(Number(s));
  }
  out.push({ id: w.getState_PrimitiveId(), net: w.getState_Net(), line: flat });
}
return out;
"""
    res = executor.invoke(session_id, code, timeout_ms=60000)
    rows = (res.get("value") or []) if res.get("ok") else []
    return {str(r.get("id")): r for r in rows}


def collect(session_id: str) -> list[dict[str, Any]]:
    ws = json.loads((ROOT / "actions" / "workspace.json").read_text(encoding="utf-8"))
    ident = json.dumps(
        {
            "projectId": ws["project_uuid"],
            "schematicName": ws["schematic_name"],
            "pageName": ws["schematic_page_name"],
        },
        ensure_ascii=False,
    )
    code = """
const opts = Object.assign({}, %s, {region: {minX: -400, minY: -400, maxX: 1600, maxY: 1400}});
const r = await eda.sch_Document.getElementsInRegion(opts);
const arr = Array.isArray(r) ? r : (r && (r.items || r.value || r.elements)) || [];
return arr.map((e) => ({
  id: e.primitiveId || e.id, type: e.type, net: e.net || null, text: e.text || null,
  x: e.x !== undefined ? e.x : (e.position && e.position.x),
  y: e.y !== undefined ? e.y : (e.position && e.position.y),
  line: Array.isArray(e.line) ? e.line.flat(Infinity) : (e.line || null)
}));
""" % ident
    res = executor.invoke(session_id, code, timeout_ms=60000)
    els = (res.get("value") or []) if res.get("ok") else []
    # 用权威导线几何覆盖 getElementsInRegion 的退化 line（见 collect_wires 文档字符串）
    auth = collect_wires(session_id)
    for e in els:
        if e.get("type") == "Wire":
            hit = auth.get(str(e.get("id")))
            if hit:
                e["line"] = hit["line"]
                e["net"] = e.get("net") or hit.get("net")
    return els


def _segments(wire: dict[str, Any]) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """转发到 verifier 的段解析：嘉立创 line 是段列表（每 4 个数一段），不是折线点序列。

    实测（L2_05 单干线）：同网多次 add_wire 会合并进同一图元，line 变成
    [[290,700],[320,700],[290,700],[290,560],…] 这种"点序列外观"，按点序列配对
    会把正交折线误判成斜线。
    """
    from actions.schematic_verifier import _wire_segments

    return _wire_segments({"items": [wire]})


def report(session_id: str) -> dict[str, Any]:
    els = collect(session_id)
    by_type: dict[str, int] = {}
    for e in els:
        by_type[str(e.get("type"))] = by_type.get(str(e.get("type")), 0) + 1

    pin_nets = executor._pin_nets(session_id)
    nets_in_use = {n for n in pin_nets.values() if n}

    # 1. 图框外
    outside = []
    for e in els:
        line = e.get("line") or []
        segs = _segments(e) if line else []
        if segs:
            xs = [c for a, b in segs for c in (a[0], b[0])]
            ys = [c for a, b in segs for c in (a[1], b[1])]
            bx = (min(xs), min(ys), max(xs), max(ys))
        else:
            x, y = e.get("x"), e.get("y")
            if x is None or y is None:
                continue
            bx = (x - MARGIN, y - MARGIN, x + MARGIN, y + MARGIN)
        if bx[2] < SHEET[0] or bx[0] > SHEET[2] or bx[3] < SHEET[1] or bx[1] > SHEET[3]:
            outside.append({"type": e.get("type"), "net": e.get("net"), "bbox": bx})

    # 2/3. 标签
    labels: dict[str, list[dict]] = {}
    for e in els:
        if e.get("type") != "NetLabel":
            continue
        labels.setdefault(str(e.get("net") or ""), []).append(e)
    power_ish = {"GND", "AGND", "DGND", "PGND", "VCC", "VDD", "VSS", "VBAT", "VIN"}
    orphan = {n: len(v) for n, v in labels.items() if n and n not in nets_in_use}
    # 电源/地这类全局网络本来就在每处器件旁各放一个符号，多标签是标准画法，不算冗余
    duplicate = {
        n: len(v)
        for n, v in labels.items()
        if len(v) > 1 and n.upper() not in power_ish and not n.upper().startswith("V")
    }

    # 4. 斜线
    diag = 0
    total_seg = 0
    wires = [e for e in els if e.get("type") == "Wire"]
    for w in wires:
        for (x1, y1), (x2, y2) in _segments(w):
            total_seg += 1
            if abs(x1 - x2) > 0.5 and abs(y1 - y2) > 0.5:
                diag += 1

    # 5. 线穿过器件本体
    # 本体范围不能直接用引脚包围盒：引脚端点就在本体边缘上，拿它判"穿过"必然假阳性。
    # 实测符号几何：R 水平摆放本体在两引脚之间内侧约 6 单位、上下各 8；
    # C 竖直摆放本体在两引脚之间内侧、左右各 8。
    comps = (executor.execute_action("get_schematic_components", {}, session_id).get("value") or {}).get("items") or []
    boxes: list[tuple[str, tuple[float, float, float, float], list[tuple[float, float]]]] = []
    for c in comps:
        if c.get("componentType") == "sheet":
            continue
        des = (c.get("designator") or (c.get("props") or {}).get("Designator") or "").strip()
        if not des:
            continue
        res = executor.execute_action("get_schematic_component_pins", {"designator": des}, session_id)
        item = next((x for x in ((res.get("value") or {}).get("items") or []) if x.get("designator") == des), None)
        pts = [(float(p["x"]), float(p["y"])) for p in (item or {}).get("pins") or []]
        if len(pts) < 2:
            continue
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        span_x, span_y = max(xs) - min(xs), max(ys) - min(ys)
        if span_x >= span_y:  # 水平器件
            boxes.append((des, (min(xs) + 6, min(ys) - 8, max(xs) - 6, max(ys) + 8), pts))
        else:  # 竖直器件
            boxes.append((des, (min(xs) - 8, min(ys) + 6, max(xs) + 8, max(ys) - 6), pts))

    over = []
    for w in wires:
        for (x1, y1), (x2, y2) in _segments(w):
            for des, (bx1, by1, bx2, by2), pins in boxes:
                if bx1 >= bx2 or by1 >= by2:
                    continue
                # 端点落在该器件引脚上的线段是"接线"，不是"压过本体"：
                # Type-C 16P 这类针脚全在同一列的连接器，引脚包围盒只有 16 单位宽的窄带，
                # 任何接到针上的线都会落进这条带里 —— 不排除就会 100% 假阳性。
                if any(abs(px - x1) <= 0.5 and abs(py - y1) <= 0.5 for px, py in pins):
                    continue
                if any(abs(px - x2) <= 0.5 and abs(py - y2) <= 0.5 for px, py in pins):
                    continue
                if abs(x1 - x2) <= 0.5:  # 竖直线
                    if not (bx1 < x1 < bx2):
                        continue
                    lo, hi = sorted((y1, y2))
                    if min(hi, by2) - max(lo, by1) > 1:
                        over.append({"wire": w.get("net"), "component": des, "seg": [(x1, y1), (x2, y2)]})
                elif abs(y1 - y2) <= 0.5:  # 水平线
                    if not (by1 < y1 < by2):
                        continue
                    lo, hi = sorted((x1, x2))
                    if min(hi, bx2) - max(lo, bx1) > 1:
                        over.append({"wire": w.get("net"), "component": des, "seg": [(x1, y1), (x2, y2)]})

    # 6. 紧凑度
    all_pts: list[tuple[float, float]] = []
    for _, b, _pins in boxes:
        all_pts.extend([(b[0], b[1]), (b[2], b[3])])
    if all_pts:
        xs = [p[0] for p in all_pts]
        ys = [p[1] for p in all_pts]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        sheet_area = (SHEET[2] - SHEET[0]) * (SHEET[3] - SHEET[1])
        ratio = round(area / sheet_area, 4)
        span = [round(max(xs) - min(xs)), round(max(ys) - min(ys))]
    else:
        ratio = 0.0
        span = [0, 0]

    # 7. 网络跨度 + 远端器件：L2_06 实测暴露的盲区 ——
    #    旧六项全过（100 分）但 C4 孤零零挂在图左侧，离它服务的 V2V5 网络 900 单位，
    #    视觉上是飞线、工程上是去耦电容放错了位置。旧尺子看不出来，所以补两项。
    pins_of: dict[str, list[str]] = {}
    for key in pin_nets:
        pins_of.setdefault(key.split(".")[0], []).append(key)
    center: dict[str, tuple[float, float]] = {}
    for des, keys in pins_of.items():
        xs, ys = [], []
        for k in keys:
            pin = k.split(".", 1)[1]
            p = executor._pin_xy(session_id, des, pin)
            if p.get("ok"):
                xs.append(float(p["value"]["x"]))
                ys.append(float(p["value"]["y"]))
        if xs:
            center[des] = (sum(xs) / len(xs), sum(ys) / len(ys))

    # 由电源符号驱动的网就是电源轨：它们本来就该横跨整页把电送到各处，
    # 拿"信号跨度超 500"罚它等于罚对了设计。所以把 netflag 上的网名并入豁免表，
    # 而不是硬编码一份 VCC/VDD 清单（新板起新名字如 VIN5V 会自动被认出来）。
    power_nets = {e.get("net") for e in els
                  if str(e.get("type", "")).lower() == "netflag" and e.get("net")}
    global_net = {"GND", "AGND", "DGND", "PGND", "VCC", "VDD", "VSS", "VBAT", "VIN"} | power_nets
    net_of_comp: dict[str, set[str]] = {}
    for des, keys in pins_of.items():
        net_of_comp[des] = {pin_nets[k] for k in keys if pin_nets.get(k)}

    far: list[dict[str, Any]] = []
    for des, nets in net_of_comp.items():
        if des not in center:
            continue
        best = None
        for other, onets in net_of_comp.items():
            if other == des or other not in center:
                continue
            shared = (nets & onets) - global_net
            if not shared:
                continue
            d = abs(center[des][0] - center[other][0]) + abs(center[des][1] - center[other][1])
            best = d if best is None else min(best, d)
        if best is not None and best > 350:
            far.append({"component": des, "nearest_same_net": round(best)})

    spans: dict[str, float] = {}
    for des, nets in net_of_comp.items():
        if des not in center:
            continue
        for n in nets:
            if not n or n.upper() in global_net:
                continue
            spans.setdefault(n, 0.0)
    for n in list(spans):
        des_list = [d for d, nets in net_of_comp.items() if n in nets and d in center]
        widest = 0.0
        for i, d1 in enumerate(des_list):
            for d2 in des_list[i + 1:]:
                widest = max(widest, abs(center[d1][0] - center[d2][0]) + abs(center[d1][1] - center[d2][1]))
        spans[n] = round(widest)
    long_span = {n: v for n, v in spans.items() if v > 500}

    score = 100
    score -= 20 * (1 if outside else 0)
    score -= 15 * (1 if orphan else 0)
    score -= 5 * (1 if diag else 0)
    score -= 10 * (1 if over else 0)
    score -= min(15, 3 * len(duplicate))
    score -= min(20, 5 * len(far))
    score -= min(15, 5 * len(long_span))

    return {
        "elements": len(els),
        "by_type": by_type,
        "outside_sheet": outside,
        "orphan_label": orphan,
        "duplicate_label": duplicate,
        "diagonal_wire": diag,
        "total_segments": total_seg,
        "wire_over_comp": over,
        "span": span,
        "compact_ratio": ratio,
        "far_component": far,
        "net_span": spans,
        "long_span": long_span,
        "score": max(0, score),
        "verdict": "PASS" if not outside and not orphan and not diag and not over else "FAIL",
    }


def main() -> int:
    sid = sys.argv[1] if len(sys.argv) > 1 else "0a0b8064-6aae-4bf9-a969-653627350b05"
    rep = report(sid)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if rep["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
