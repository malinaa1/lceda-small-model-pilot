"""PCB 几何基元：把 dump 出来的状态变成可推理的对象。

约定：
- 单位统一 mil（EDA 原生单位，1 mil = 0.0254 mm）。
- 焊盘局部坐标 = 焊盘绝对坐标 − 器件原点；旋转只作用在局部坐标上，
  这样布局搜索可以在"局部"层面反复试算而不必回读 EDA。
- 焊盘尺寸 EDA 侧取不到（getState_PadWidth 不存在），用 PAD_HALF 的
  保守方框近似：宁可把走廊算窄，也不要算出"看着能过其实过不去"。
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

PAD_HALF = 15.0        # 焊盘半边长兜底（真实尺寸从 getState_Pad 取，取不到才用它）
COURTYARD_PAD = 18.0   # 默认外形余量
SMALL_PAD = 40.0       # 小件（0603/SOT/二极管）丝印比焊盘外扩的量
BIG_PAD = 470.0        # 大件（18650 座/模组）塑壳外扩的量（DRC 认外形，不认焊盘）
TRACK_W = 10.0         # 默认走线宽
MIN_CLEAR = 4.0       # 线-线间距：本工程 DRC 实测 0.102mm=4mil（板厂两层面板能力）
GRID = 5.0             # 布局吸附栅格（5 mil，和 EDA 网格一致；25mil 太粗会把排好的间距又挤掉）


def _margin(c: "Comp") -> float:
    if not c.pads:
        return COURTYARD_PAD
    xs = [p.dx for p in c.pads]
    ys = [p.dy for p in c.pads]
    area = max(1.0, (max(xs) - min(xs)) * (max(ys) - min(ys)))
    return BIG_PAD if area > 200000 else SMALL_PAD


def rot(dx: float, dy: float, deg: float) -> tuple[float, float]:
    d = round(deg) % 360
    if d == 0:
        return dx, dy
    if d == 90:
        return -dy, dx
    if d == 180:
        return -dx, -dy
    if d == 270:
        return dy, -dx
    # 非 90 度整数倍：按真角度转（EDA 允许任意角度，但布局只用到 0/90/180/270）
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return dx * c - dy * s, dx * s + dy * c


@dataclass
class Pad:
    num: str
    net: str
    dx: float
    dy: float
    w: float = 2 * PAD_HALF
    h: float = 2 * PAD_HALF


@dataclass
class Comp:
    designator: str
    footprint: str
    x: float
    y: float
    rotation: float = 0.0
    layer: int = 1
    pads: list[Pad] = field(default_factory=list)

    def pad_xy(self, p: Pad, x: float | None = None, y: float | None = None,
               deg: float | None = None) -> tuple[float, float]:
        rx, ry = rot(p.dx, p.dy, self.rotation if deg is None else deg)
        return (self.x if x is None else x) + rx, (self.y if y is None else y) + ry

    def pads_abs(self, x: float | None = None, y: float | None = None,
                 deg: float | None = None) -> list[tuple[str, str, float, float]]:
        out = []
        for p in self.pads:
            px, py = self.pad_xy(p, x, y, deg)
            out.append((p.num, p.net, px, py))
        return out

    def bbox_local(self) -> tuple[float, float, float, float]:
        """局部（未旋转）封装外框：焊盘外框 + 本器件的外形余量。

        余量分两档：小件（0603/SOT）丝印只比焊盘大几个 mil，给 40；
        大件（18650 电池座、模组）丝印/塑壳远远超过焊盘，给 150 ——
        DRC 认的是封装外形，拿焊盘外框当外形去排板，会被判一片"器件间距 0"。
        """
        if not self.pads:
            return (-25, -25, 25, 25)
        xs = [p.dx + p.w / 2 for p in self.pads] + [p.dx - p.w / 2 for p in self.pads]
        ys = [p.dy + p.h / 2 for p in self.pads] + [p.dy - p.h / 2 for p in self.pads]
        m = _margin(self)
        return (min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m)

    def bbox_abs(self, x: float | None = None, y: float | None = None,
                 deg: float | None = None) -> tuple[float, float, float, float]:
        x = self.x if x is None else x
        y = self.y if y is None else y
        deg = self.rotation if deg is None else deg
        x1, y1, x2, y2 = self.bbox_local()
        pts = [rot(cx, cy, deg) for cx in (x1, x2) for cy in (y1, y2)]
        xs = [x + p[0] for p in pts]
        ys = [y + p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)


def load(path: str | Path) -> list[Comp]:
    st = json.loads(Path(path).read_text(encoding="utf-8"))
    comps = []
    for c in st["components"]:
        pads = []
        for p in c["pads"]:
            w = p.get("w") or p.get("pw") or 2 * PAD_HALF
            h = p.get("h") or p.get("ph") or 2 * PAD_HALF
            pads.append(Pad(
                num=str(p["num"]),
                net=str(p["net"] or ""),
                dx=p["x"] - c["x"],
                dy=p["y"] - c["y"],
                w=float(w), h=float(h),
            ))
        comps.append(Comp(c["designator"], c["footprint"], c["x"], c["y"],
                          c["rotation"], c["layer"], pads))
    return comps


def nets_of(comps: list[Comp]) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for c in comps:
        for p in c.pads:
            if p.net:
                out.setdefault(p.net, []).append((c.designator, p.num))
    return out


def hpwl(comps: list[Comp], placement: dict[str, tuple[float, float, float]],
         nets: dict[str, list[tuple[str, str]]] | None = None) -> float:
    """各网络半周长之和（PCB 布局的标准代价函数，和走线长度强相关）。"""
    nets = nets or nets_of(comps)
    by = {c.designator: c for c in comps}
    total = 0.0
    for net, pins in nets.items():
        xs, ys = [], []
        for des, num in pins:
            c = by.get(des)
            if c is None or des not in placement:
                continue
            px, py, pdeg = placement[des]
            pad = next((p for p in c.pads if p.num == num), None)
            if pad is None:
                continue
            x, y = c.pad_xy(pad, px, py, pdeg)
            xs.append(x)
            ys.append(y)
        if len(xs) < 2:
            continue
        total += (max(xs) - min(xs)) + (max(ys) - min(ys))
    return total


def overlap_area(a: tuple[float, float, float, float],
                 b: tuple[float, float, float, float], gap: float = 10.0) -> float:
    ox = min(a[2], b[2] + gap) - max(a[0], b[0] - gap)
    oy = min(a[3], b[3] + gap) - max(a[1], b[1] - gap)
    if ox <= 0 or oy <= 0:
        return 0.0
    return ox * oy
