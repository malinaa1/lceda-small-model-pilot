"""离线布线状态归一化与单位清洗工具。

解决三个在沙箱 sb_demo 上真机复盘出的 Track B 硬伤：
1. 自由焊盘遗漏：Component.getAllPins() 不含自由放置的独立焊盘（如 sb_demo 的 e313），
   漏掉后离线以为连通、真机 DRC 报非 GND 未连（飞线）。
2. pad 尺寸单位混用：pad 数组 ['ELLIPSE', 1.524, 60] 中 1.524 为 mm、60 为 mil，
   直接取 1.524 当 mil 会把 60x60mil 焊盘缩成 1.5mil，间距/连通判定全错。
3. 孔信息 SLOT 尺寸异常：通孔槽孔宽 w 出现 0.04（inch）或 39.37（mil）混用。
"""
from __future__ import annotations
from typing import Any

MM_TO_MIL = 39.3700787402


def pad_size_mil(raw_w: Any, raw_h: Any = None) -> float:
    """把可能混用 mm / mil 的焊盘尺寸归一成 mil（取较大的物理真实值，不缩不放大）。"""
    vals = []
    for v in (raw_w, raw_h):
        if isinstance(v, (int, float)) and v > 0:
            vals.append(float(v))
    if not vals:
        return 40.0
    hi, lo = max(vals), min(vals)
    # 若同时出现一个典型 mm 值（0.5~10）与一个典型 mil 值（15~200），两者是同一物理尺寸的不同单位，优先取 mil
    if 0.4 <= lo <= 10 and 15 <= hi <= 300 and abs(lo * MM_TO_MIL - hi) < max(5.0, hi * 0.08):
        return hi
    # 单一值若极小（<8）多半是 mm 单位误读
    if len(vals) == 1 and vals[0] < 8:
        return round(vals[0] * MM_TO_MIL, 3)
    return hi


def normalize_pad_dict(p: dict[str, Any]) -> dict[str, Any]:
    """清洗单个焊盘 dict 的 w/h/hole 尺寸到统一 mil。"""
    out = dict(p)
    if isinstance(out.get("pad"), (list, tuple)) and len(out["pad"]) >= 3 and isinstance(out["pad"][1], (int, float)):
        size = pad_size_mil(out["pad"][1], out["pad"][2])
        out["w"] = size
        out["h"] = size
    elif "w" in out:
        out["w"] = pad_size_mil(out.get("w"), out.get("h"))
        out["h"] = out.get("h", out["w"])
        if isinstance(out.get("h"), (int, float)):
            out["h"] = pad_size_mil(out.get("w"), out.get("h"))
    hole = out.get("hole")
    if isinstance(hole, dict):
        h = dict(hole)
        raw = h.get("raw")
        if isinstance(raw, list) and len(raw) >= 3 and isinstance(raw[1], (int, float)):
            vals = [float(x) for x in raw[1:] if isinstance(x, (int, float)) and x > 0]
            if vals:
                mm_cand = [v * MM_TO_MIL for v in vals if v < 20]
                mil_cand = [v for v in vals if 4 <= v <= 300]
                # 优先取与 mm 换算值接近的 mil 值，否则取合理最大值
                best = None
                for mc in mm_cand:
                    for mcand in mil_cand:
                        if abs(mc - mcand) < max(4.0, mc * 0.1):
                            best = mcand
                h["wMil"] = best if best else max(mm_cand + mil_cand)
        out["hole"] = h
    return out


def merge_free_pads(component_pins: list[dict[str, Any]], all_pcb_pads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """把不在器件引脚列表里的自由独立焊盘合并进离线布线状态。

    all_pcb_pads 元素需含 id/x/y/w/h/net/layer（layer 非 1/2 的通孔记 multi=True 或 hole）。
    自由焊盘 net 为空时也必须保留为避障障碍（昨夜 VBUS 撞 J1_B5 空网络焊盘的教训）。
    """
    used = {(round(float(p["x"]), 1), round(float(p["y"]), 1)) for p in component_pins if "x" in p and "y" in p}
    merged = [normalize_pad_dict(p) for p in component_pins]
    for p in all_pcb_pads:
        if "x" not in p or "y" not in p:
            continue
        key = (round(float(p["x"]), 1), round(float(p["y"]), 1))
        if key in used:
            continue
        used.add(key)
        q = normalize_pad_dict(p)
        q.setdefault("freePad", True)
        q.setdefault("net", p.get("net") or "")
        merged.append(q)
    return merged
