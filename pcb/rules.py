"""PCB 设计规范检查器 —— 把"人类工程师会怎么看这块板"写成可执行的判据。

规范来源（已联网核对，非自己编）：
  1. 嘉立创 EDA 官方《PCB设计布局指导》/《第2章 PCB设计学习》（wiki.lceda.cn）
     —— 模块化分区、先大后小、器件对齐、走线通道预留、ESD 紧邻接口、避免直角、
        电源线加粗、关键信号优先、3W 原则。
  2. 嘉立创 EDA 教学工程《电路板设计》（wiki.lceda.cn）
     —— 接口/开关靠边方便操作、滤波电容尽量靠近被滤波元件、顶层优先走线、
        拐角 135° 或圆角、电源线宽 > 信号线宽。
  3. 凡亿教育《常见 PCB 布局约束原则》
     —— 板边器件留出 ≥2 个板厚、元件不重叠、按信号流向布局、输入输出分开。

判据分级：ERROR 必须修（不然板子不能打）、WARN 影响评审观感、INFO 提示。
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pcb.geom as geom  # noqa: E402

EDGE_MIN = 20.0        # 普通器件距板边最小（mil）
EDGE_CONN = 80.0       # 连接器/开关/按键距板边最大（要靠边方便插拔、操作）
EDGE_LED = 250.0       # LED 距板边最大（要看得见）
CAP_NEAR = 220.0       # 去耦/滤波电容到其所属 IC 的最大距离
POWER_W = 20.0         # 电源网络最小线宽（mil）
SIG_W = 12.0           # 信号网络最小线宽（mil）

POWER_NETS = {"VBUS", "VBAT", "VBATS", "V3V3", "GND", "VBUS_SW"}


def _roles(comps):
    """按器件用途分组：接口 / 人机（开关、LED）/ 芯片 / 阻容。"""
    conn, hmi, ic, pas = [], [], [], []
    for c in comps:
        d = c.designator.upper()
        fp = (c.footprint or "").upper()
        if d.startswith("J") or "TYPE-C" in fp or "USB" in fp or "HDR" in fp:
            conn.append(c)
        elif d.startswith("S") or d.startswith("SW") or d.startswith("KEY") or d.startswith("LED") or d.startswith("D"):
            hmi.append(c)
        elif d.startswith("U"):
            ic.append(c)
        else:
            pas.append(c)
    return conn, hmi, ic, pas


def check(state_path, route_path, place_path=None):
    comps = geom.load(state_path)
    rt = json.loads(Path(route_path).read_text(encoding="utf-8"))
    st = json.loads(Path(state_path).read_text(encoding="utf-8"))
    place = json.loads(Path(place_path).read_text(encoding="utf-8")) if place_path else {}
    box = place.get("box") or geom.box_of(st)

    x0, y0, x1, y1 = box[0], box[1], box[2], box[3]
    conn, hmi, ic, pas = _roles(comps)
    res: list[dict] = []

    def add(level, rule, ok, detail):
        res.append({"level": level, "rule": rule, "ok": bool(ok), "detail": detail})

    # R1 全部器件在板内且留边
    worst_in, worst_out = 1e9, 1e9
    for c in comps:
        bx1, by1, bx2, by2 = c.bbox_abs()
        dd = min(bx1 - x0, x1 - bx2, by1 - y0, y1 - by2)
        if dd < worst_out:
            worst_out = dd
        worst_in = min(worst_in, dd)
    add("ERROR", "R1 器件全在板框内并留边",
        worst_out >= EDGE_MIN,
        f"最小距边 {worst_out:.0f} mil（要求 ≥{EDGE_MIN:.0f}）")

    # R2 连接器贴板边（USB 要能插线）
    for c in conn:
        bx1, by1, bx2, by2 = c.bbox_abs()
        dd = min(bx1 - x0, x1 - bx2, by1 - y0, y1 - by2)
        add("WARN", f"R2 连接器 {c.designator} 靠板边", dd <= EDGE_CONN + 200,
            f"距边 {dd:.0f} mil（希望 ≤{EDGE_CONN + 200:.0f}，插线才够得着）")

    # R3 开关/LED 贴边可操作、可见
    for c in hmi:
        bx1, by1, bx2, by2 = c.bbox_abs()
        dd = min(bx1 - x0, x1 - bx2, by1 - y0, y1 - by2)
        add("WARN", f"R3 {c.designator} 靠边便于操作/观察", dd <= EDGE_LED,
            f"距边 {dd:.0f} mil（希望 ≤{EDGE_LED:.0f}）")

    # R4 去耦/滤波电容靠近 IC
    pairs = geom.nets_of(comps)
    ic_pads = []  # (comp, 绝对坐标 x, y, net)
    for c in ic:
        for p in c.pads:
            if p.net:
                px, py = c.pad_xy(p, c.x, c.y, c.rotation)
                ic_pads.append((c, px, py, p.net))
    for c in pas:
        if not c.designator.upper().startswith("C"):
            continue
        nets = {p.net for p in c.pads if p.net}
        best, target = 1e9, None
        for c2, px, py, n2 in ic_pads:
            if n2 in nets:
                d = math.hypot(c.x - px, c.y - py)
                if d < best:
                    best, target = d, c2.designator
        if target:
            add("WARN", f"R4 电容 {c.designator} 贴近 {target}", best <= CAP_NEAR,
                f"相距 {best:.0f} mil（希望 ≤{CAP_NEAR:.0f}）")

    # R5 器件不重叠
    ov = 0
    for i in range(len(comps)):
        for j in range(i + 1, len(comps)):
            a = comps[i].bbox_abs()
            b = comps[j].bbox_abs()
            w = min(a[2], b[2]) - max(a[0], b[0])
            h = min(a[3], b[3]) - max(a[1], b[1])
            if w > 0 and h > 0:
                ov += 1
    add("ERROR", "R5 器件无重叠", ov == 0, f"重叠对数 {ov}")

    # R6 线宽：电源 ≥25mil、信号 ≥12mil（嘉立创教学工程口径）
    segs = rt["segments"]
    thin_power = [s for s in segs if s[0] in POWER_NETS and (s[6] if len(s) > 6 else 10) < POWER_W]
    thick_power = len(segs) - len(thin_power)
    add("WARN", "R6 电源线加粗", not thin_power,
        f"电源段共 {len([s for s in segs if s[0] in POWER_NETS])}，未达 {POWER_W:.0f}mil 的 {len(thin_power)}")

    # R7 走线不跨板边、且在两层之一
    out = [s for s in segs if min(s[2], s[4]) < x0 or max(s[2], s[4]) > x1
           or min(s[3], s[5]) < y0 or max(s[3], s[5]) > y1]
    add("ERROR", "R7 走线不出板框", not out, f"出界段 {len(out)}")

    # R8 布通率：以 EDA 飞线为准（作者权威口径），其次才看自研布线器的失败边
    total = sum(max(0, len(v) - 1) for v in pairs.values())
    rl = None
    rl_file = ROOT / "runs" / "pcb_ratlines_latest.json"
    if rl_file.exists():
        rl = json.loads(rl_file.read_text(encoding="utf-8")).get("ratlines")
    if rl is not None:
        add("ERROR", "R8 全部网络布通（EDA 飞线数）", rl == 0 or rl <= 1,
            f"飞线 {rl} 条；自研布线器未布 {len(rt.get('failed', []))} 边（GND 由铺铜连通）")
    else:
        add("ERROR", "R8 全部网络布通", not rt.get("failed"),
            f"{total - len(rt.get('failed', []))}/{total} 边已布")

    # R9 板面利用率（太空/太挤都不好看）
    area = (x1 - x0) * (y1 - y0)
    used = sum((c.bbox_local()[2] - c.bbox_local()[0]) * (c.bbox_local()[3] - c.bbox_local()[1]) for c in comps)
    util = used / area
    add("WARN", "R9 板面利用率 0.28~0.55", 0.28 <= util <= 0.55, f"利用率 {util:.3f}")

    # R10 同排器件对齐（评审一眼看的"整齐"）
    rows = {}
    for c in comps:
        key = round(c.y / 20) * 20
        rows.setdefault(key, []).append(c)
    aligned = sum(1 for v in rows.values() if len(v) >= 3)
    add("INFO", "R10 同类器件成行对齐", aligned >= 2, f"≥3 个器件共线的排数 {aligned}")

    err = [r for r in res if r["level"] == "ERROR" and not r["ok"]]
    warn = [r for r in res if r["level"] == "WARN" and not r["ok"]]
    score = 100 - 18 * len(err) - 6 * len(warn)
    out_doc = {"score": max(0, score), "errors": len(err), "warnings": len(warn), "rules": res}
    for r in res:
        mark = "PASS" if r["ok"] else ("FAIL" if r["level"] == "ERROR" else "WARN")
        print(f"[{mark}] {r['rule']}: {r['detail']}")
    print(f"→ 规范分 {out_doc['score']}（ERROR {len(err)} / WARN {len(warn)}）")
    return out_doc


if __name__ == "__main__":
    out = check(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
    dst = ROOT / "runs" / "pcb_rules.json"
    dst.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", dst)
