"""模板静态走线模拟（不碰 EDA）：按 binder 动作顺序模拟 attach_port/connect_pins 选路。

用途：真机验证前先离线预检模板——每条 connect_pins 能否找到几何干净路径、
全部端口/导线之间是否存在跨网端点接触（EDA 会判成相连 → 短路回滚）。
connect_pins 的路径直接调用 executor 同款 geometry.path_candidates / path_conflict，
因此选路结果与真机一致（真机额外有画后回读兜底）。

用法: python scratch/simulate_template_static.py <tid> [<tid> ...]
退出码: 0 全部通过；1 有失败/接触。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

from actions import geometry  # noqa: E402
from actions import pin_table  # noqa: E402
import build_draw_traj as bdt  # noqa: E402


def _on_seg(p, a, b, tol=0.01):
    if abs(a[0] - b[0]) < tol and abs(p[0] - a[0]) < tol:
        return min(a[1], b[1]) - tol <= p[1] <= max(a[1], b[1]) + tol
    if abs(a[1] - b[1]) < tol and abs(p[1] - a[1]) < tol:
        return min(a[0], b[0]) - tol <= p[0] <= max(a[0], b[0]) + tol
    return False


def simulate(tid: str) -> tuple[bool, list[str]]:
    t = json.loads((bdt.LIB / f"{tid}.json").read_text(encoding="utf-8"))
    lcsc = {b["designator"]: b.get("lcsc") for b in t.get("bom", [])}
    pos = {p["designator"]: p for p in t.get("place", [])}
    pins, pininfo, bodies, notes = [], {}, [], []
    for d, p in pos.items():
        got = pin_table.pins_of(lcsc[d], p["x"], p["y"], p.get("rotation", 0), p.get("mirror", False)) or []
        pts = []
        for q in got:
            pins.append((q["x"], q["y"], f"{d}.{q['pinNumber']}"))
            pininfo[f"{d}.{q['pinNumber']}"] = q
            pts.append((q["x"], q["y"], q.get("side")))
        body = geometry.component_body(pts)
        if body:
            bodies.append((d, body))
    segs: list[tuple[str, tuple]] = []  # (net, (p1, p2))

    def add(net, pts):
        for a, b in zip(pts, pts[1:]):
            segs.append((net, (tuple(a), tuple(b))))

    ok = True
    for i, s in enumerate(t.get("steps", [])):
        act, a = s.get("action"), s.get("arguments", {})
        if act == "attach_port":
            key = f"{a['designator']}.{a['pin']}"
            q = pininfo.get(key)
            if not q:
                ok = False
                notes.append(f"{i} attach {key} 引脚不存在")
                continue
            px, py, pts = geometry.attach_port_geometry(q["x"], q["y"], q.get("side"), a.get("style"), a.get("offset"))
            add(a.get("net_name"), pts)
        elif act == "connect_pins":
            ka, kb = f"{a['a_designator']}.{a['a_pin']}", f"{a['b_designator']}.{a['b_pin']}"
            qa, qb = pininfo.get(ka), pininfo.get(kb)
            if not (qa and qb):
                ok = False
                notes.append(f"{i} connect {ka}->{kb} 引脚缺失")
                continue
            A = {"x": qa["x"], "y": qa["y"], "side": qa.get("side")}
            B = {"x": qb["x"], "y": qb["y"], "side": qb.get("side")}
            clean, rejected = [], []
            for cand in geometry.path_candidates(A, B):
                why = geometry.path_conflict(cand, pins, [sg for _n, sg in segs], {ka, kb}, bodies)
                if why:
                    rejected.append(why)
                else:
                    clean.append(cand)
            if not clean:
                ok = False
                notes.append(f"{i} connect {a.get('net')} {ka}->{kb} NO CLEAN PATH（{len(rejected)} 条候选被拒）")
                continue
            add(a.get("net"), clean[0])
        elif act == "add_wire":
            add(a.get("net"), a.get("points") or [])
    # 跨网端点接触（T 形搭接 → EDA 会连成同一网）
    touches = []
    for i in range(len(segs)):
        ni, (a1, a2) = segs[i]
        for j in range(i + 1, len(segs)):
            nj, (b1, b2) = segs[j]
            if ni == nj:
                continue
            for p in (a1, a2):
                if _on_seg(p, b1, b2):
                    touches.append((ni, nj, p))
            for p in (b1, b2):
                if _on_seg(p, a1, a2):
                    touches.append((ni, nj, p))
    if touches:
        ok = False
        notes.append(f"跨网端点接触 {len(touches)} 处: {touches[:5]}")
    return ok, notes


def main(argv=None) -> int:
    tids = (argv or sys.argv)[1:]
    if "--all" in tids:
        tids = sorted(bdt.list_placeable_templates(bdt.LIB))
    if not tids:
        print(__doc__)
        return 2
    bad = 0
    for tid in tids:
        ok, notes = simulate(tid)
        print(("PASS " if ok else "FAIL ") + tid + ("" if ok else " :: " + " | ".join(notes)))
        bad += int(not ok)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
