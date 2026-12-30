"""把 PCB 真实状态画成 PNG：板框 + 器件外形/焊盘 + 走线 + 过孔。

用途：EDA 的画布截图在无桌面环境下会冻结，这个渲染器用 API 回读的
真实几何（state dump）出图，作为"看得见的验收"与回归基线。

用法：
  python pcb\\render.py runs\\pcb_state_floor.json [out.png]
坐标：mil，y 轴向上（EDA 的 y 为负向下，渲染时翻转）。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
TARGET_W = 1700  # 目标图像宽度（px）
PAD = 120  # 画布外留白（mil）


def font(size: int):
    for name in ("consola.ttf", "arial.ttf", "msyh.ttc"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()


def rot_rect(x: float, y: float, w: float, h: float, ang_deg: float):
    a = math.radians(ang_deg)
    ca, sa = math.cos(a), math.sin(a)
    pts = []
    for dx, dy in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
        pts.append((x + dx * ca - dy * sa, y + dx * sa + dy * ca))
    return pts


def main() -> None:
    state_path = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else state_path.with_suffix(".png")
    st = json.loads(state_path.read_text(encoding="utf-8"))
    raw = st.get("outline") or []
    box = None
    if isinstance(raw, dict):
        raw = [raw]
    for item in raw:
        src = item.get("src") if isinstance(item, dict) else None
        if item.get("layer") not in (11, "11") and src is None:
            continue
        if isinstance(src, list) and src and src[0] == "R":
            _, bx, by, bw, bh = src[:5]
            box = [bx, by, bx + bw, by + bh]
            break
    if not box and raw and isinstance(raw, list) and all(isinstance(v, (int, float)) for v in raw):
        box = raw
    if not box or len(box) != 4:
        xs = [p["x"] for c in st["components"] for p in c["pads"]]
        ys = [p["y"] for c in st["components"] for p in c["pads"]]
        box = [min(xs) - 100, min(ys) - 100, max(xs) + 100, max(ys) + 100]
    x0, y0, x1, y1 = [float(v) for v in box]

    span = max(x1 - x0, (y1 - y0) * 1.4) + 2 * PAD
    SCALE = max(0.3, min(8.0, TARGET_W / span))
    W = int((x1 - x0 + 2 * PAD) * SCALE)
    H = int((y1 - y0 + 2 * PAD) * SCALE)
    img = Image.new("RGB", (W, H), (16, 18, 24))
    d = ImageDraw.Draw(img)
    f = font(15)
    fs = font(11)

    def px(x: float, y: float):
        return ((x - x0 + PAD) * SCALE, (y1 - y + PAD) * SCALE)

    # 板框
    d.rectangle([px(x0, y1), px(x1, y0)], outline=(240, 80, 200), width=3)
    # 网格 500mil
    gx = math.floor(x0 / 500) * 500
    while gx <= x1:
        d.line([px(gx, y0), px(gx, y1)], fill=(38, 42, 52))
        gx += 500
    gy = math.floor(y0 / 500) * 500
    while gy <= y1:
        d.line([px(x0, gy), px(x1, gy)], fill=(38, 42, 52))
        gy += 500

    # 走线
    for t in st.get("tracks") or []:
        pts = t.get("points") or []
        if len(pts) < 2 and t.get("x1") is not None:
            pts = [(t["x1"], t["y1"]), (t["x2"], t["y2"])]
        if len(pts) < 2:
            continue
        net = t.get("net") or ""
        col = (255, 140, 40) if t.get("layer") in (1, "1") else (120, 200, 255)
        if net == "GND":
            col = (90, 200, 120)
        w = t.get("width") or t.get("w") or 10
        d.line([px(*p) for p in pts], fill=col, width=max(2, int(w * SCALE * 0.6)))
    for v in st.get("vias") or []:
        cx, cy = px(v["x"], v["y"])
        r = max(3, int(6 * SCALE * 0.5))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(255, 220, 90), width=2)

    # 器件
    for c in st["components"]:
        des = c["designator"]
        pads = c.get("pads") or []
        if not pads:
            continue
        xs = [p["x"] for p in pads]
        ys = [p["y"] for p in pads]
        bx0, bx1, by0, by1 = min(xs), max(xs), min(ys), max(ys)
        # 元件外形（按焊盘外扩一个丝印余量）
        m = 28
        d.rectangle([px(bx0 - m, by1 + m), px(bx1 + m, by0 - m)], outline=(120, 130, 150), width=2)
        for p in pads:
            w, h = p.get("w") or 20, p.get("h") or 20
            pts = rot_rect(p["x"], p["y"], w, h, p.get("rot") or 0)
            fill = (200, 170, 60) if p.get("layer") == 1 else (70, 110, 200)
            d.polygon([px(*q) for q in pts], fill=fill)
        tx, ty = px((bx0 + bx1) / 2, by0)
        d.text((tx - 10, ty + 6), des, font=f, fill=(230, 235, 245))

    d.text((14, 10), f"{state_path.name}  board {x1 - x0:.0f}x{y1 - y0:.0f} mil  "
                     f"parts {len(st['components'])}  tracks {len(st.get('tracks') or [])}  "
                     f"vias {len(st.get('vias') or [])}", font=fs, fill=(200, 210, 230))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out)
    print("saved", out, img.size)


if __name__ == "__main__":
    main()
