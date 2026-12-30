"""PCB 布局器：给定网表与封装尺寸，求"连线最短 + 不重叠 + 贴边器件各就各位"的摆放。

为什么不用 EDA 自带的自动布局
------------------------------
专业版自动布局是黑盒、结果不可复现、也拿不到分数；而我们要的是
**可解释、可回滚、可打分**的布局：代价函数就是 HPWL（各网络半周长之和），
它和最终布线长度强相关，也是 EDA 业界标准布局目标。

三段式
------
1) 定板框：按器件总面积 + 目标填充率反推，长宽比 2.2:1（电池座横躺的典型形状）。
2) 构造初值：货架装箱（shelf packing），**保证零重叠、零出板**——
   退火最怕从"一片重叠"起步，硬约束梯度会把软目标彻底淹没。
3) 模拟退火：硬约束用 1e6 级罚因子做字典序优先，HPWL 只在可行解之间比较。
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb import geom  # noqa: E402

SNAP = geom.GRID
PACK_GAP = 90.0       # 装箱时器件之间的缝（留足，好让布线有走廊）
VIOL_GAP = 55.0       # 判违规的间距门限：封装之间至少 55mil ≈ 两条 10mil 线 + 间距
HARD = 1.0e6          # 保留常量名（历史引用）；实际罚因子见 OV_W / OUT_W
OV_W = 100.0          # 重叠罚（× sqrt(重叠面积)）
OUT_W = 5000.0        # 出板罚（× 出界距离）
HPWL_W = 1.0


def clusters() -> dict[str, str]:
    """功能簇：按 H09 电路的模块划分（充电 / 电池开关 / 保护 / 稳压 / 指示）。"""
    return {
        "J1": "in", "C1": "in", "U1": "in", "R9": "in", "D3": "in", "R8": "in",
        "BT1": "bat", "S1": "bat",
        "U3": "prot", "U4": "prot", "R1": "prot", "R2": "prot", "R3": "prot",
        "R4": "prot", "R5": "prot", "D2": "prot",
        "U2": "out", "C2": "out", "C3": "out", "C4": "out",
        "D1": "led", "R7": "led",
    }


ORDER = {"in": 0, "bat": 1, "prot": 2, "out": 3, "led": 4}


def area_of(c: geom.Comp) -> float:
    x1, y1, x2, y2 = c.bbox_local()
    return (x2 - x1) * (y2 - y1)


def pick_box(comps: list[geom.Comp], fill: float = 0.34, ratio: float = 1.75) -> tuple[float, float, float, float]:
    """按"电池座占一条底带、其余器件铺在上方"的机械结构反推板框。

    教训：直接按总面积/填充率给 3900×1800 时，18650 座（2870×826）横贯整板中带，
    器件被挤成顶部一条线、中下部大片空着——评审一眼就是"不会画板"。
    所以板高必须 = 电池座高度 + 足够放 2~3 行小器件的净空。
    """
    big = max(comps, key=area_of)
    bx1, by1, bx2, by2 = big.bbox_local()
    bw, bh = bx2 - bx1, by2 - by1
    rest = [c for c in comps if c is not big]
    a_rest = sum(area_of(c) for c in rest)
    w = max(bw + 900, 3200)
    h_band = math.sqrt(a_rest / fill)          # 器件区需要的面积换算成高度
    h = bh + h_band + 220
    w = math.ceil(w / 100) * 100
    h = math.ceil(max(h, w / ratio) / 100) * 100
    return (0.0, -h, w, 0.0)


def shelf_pack(comps: list[geom.Comp], box) -> dict[str, tuple[float, float, float]]:
    """电池座压底带 → 其余器件在剩余净空里按簇自下而上铺。保证零重叠、零出板。"""
    cl = clusters()
    x0, y0, x1, y1 = box
    margin = 60.0
    big = max(comps, key=area_of)
    place: dict[str, tuple[float, float, float]] = {}
    bx1, by1, bx2, by2 = big.bbox_local()
    place[big.designator] = (round((x0 + margin - bx1) / SNAP) * SNAP,
                             round((y0 + margin - by1) / SNAP) * SNAP, 0.0)
    big_top = y0 + margin + (by2 - by1)

    order = sorted([c for c in comps if c is not big],
                   key=lambda c: (ORDER.get(cl.get(c.designator, "out"), 9), -area_of(c)))
    cx, cy, row_h = x0 + margin, big_top + PACK_GAP, 0.0
    for c in order:
        bx1, by1, bx2, by2 = c.bbox_local()
        w, h = bx2 - bx1, by2 - by1
        if cx + w > x1 - margin and cx > x0 + margin:
            cx = x0 + margin
            cy += row_h + PACK_GAP
            row_h = 0.0
        place[c.designator] = (round((cx - bx1) / SNAP) * SNAP, round((cy - by1) / SNAP) * SNAP, 0.0)
        cx += w + PACK_GAP
        row_h = max(row_h, h)
    return place


def cost(comps, place, nets, box) -> tuple[float, float, list]:
    """返回 (总代价, HPWL, 违规清单)。

    罚因子要能"跨得过去"：装箱初值本来就挤得很紧，任何 5~400mil 的移动
    都会撞上邻居。如果罚因子给到 1e6 级，退火连一步都接受不了（实测接受率 0），
    所以用 sqrt 型软罚——重叠 2000mil² 只罚 ~7k，比 HPWL 量级略小，
    高温阶段能穿过不可行域，低温阶段自然被压回零。
    """
    hp = geom.hpwl(comps, place, nets)
    # 去耦/滤波电容必须贴着它服务的芯片（嘉立创教学工程口径）。
    # 只靠 HPWL 管不住这条：HPWL 是"整网半周长"，电容挪远一点对网长影响很小，
    # 但对滤波效果是致命的，所以单独加一项。
    cap = 0.0
    for c in comps:
        if not c.designator.upper().startswith("C"):
            continue
        mynets = {p.net for p in c.pads if p.net}
        px, py, _ = place[c.designator]
        best = 1e9
        for c2 in comps:
            if not c2.designator.upper().startswith("U"):
                continue
            for p in c2.pads:
                if p.net in mynets:
                    x2, y2 = c2.pad_xy(p, *place[c2.designator])
                    d = math.hypot(px - x2, py - y2)
                    best = min(best, d)
        if best < 1e9:
            cap += max(0.0, best - 120.0)
    hard = 0.0
    viol = []
    bbs = {}
    for c in comps:
        bb = c.bbox_abs(*place[c.designator])
        # 板框内再留 25mil 安全边（板边不走线，也不摆器件）
        if bb[0] < box[0] + 25 or bb[1] < box[1] + 25 or bb[2] > box[2] - 25 or bb[3] > box[3] - 25:
            d = (max(0, box[0] + 25 - bb[0]) + max(0, box[1] + 25 - bb[1])
                 + max(0, bb[2] - box[2] + 25) + max(0, bb[3] - box[3] + 25))
            hard += OUT_W * d
            viol.append(("out", c.designator, round(d)))
        bbs[c.designator] = bb
    keys = list(bbs)
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            ov = geom.overlap_area(bbs[keys[i]], bbs[keys[j]], VIOL_GAP)
            if ov > 0:
                hard += OV_W * math.sqrt(ov)
                viol.append(("overlap", keys[i], keys[j], round(ov)))
    return hard + HPWL_W * hp + 1.2 * cap, hp, viol


def pin_edges(comps, nets, box, place) -> tuple[dict, set[str]]:
    """把"必须靠边"的器件钉到板边：LED 靠上边看得见、开关靠右边能按、USB 靠左边能插。

    依据嘉立创教学工程与凡亿的布局原则：接口/开关/指示器件贴边，且贴边方向要朝外。
    做法不是硬塞，而是沿目标边滑动搜索——只接受"零重叠、在板内"的位置，
    在合法位置里挑 HPWL 最小的那个，所以既满足人机要求又不会把走线拉爆。
    """
    by = {c.designator: c for c in comps}
    TARGET = {"J1": "left", "S1": "right", "D1": "top", "D2": "top", "D3": "top"}
    pinned: set[str] = set()
    out = dict(place)
    margin = 30.0
    for des, edge in TARGET.items():
        c = by.get(des)
        if c is None:
            continue
        bx1, by1, bx2, by2 = c.bbox_local()
        w, h = bx2 - bx1, by2 - by1
        best = None
        if edge in ("left", "right"):
            xs = (box[0] + margin - bx1) if edge == "left" else (box[2] - margin - bx2)
            span = (box[1] + margin, box[3] - margin - h)
            step = 50.0
            y = span[0]
            while y <= span[1]:
                for rot in (0, 90, 180, 270):
                    cand = (round(xs / SNAP) * SNAP, round((y - by1) / SNAP) * SNAP, rot)
                    try_cost = out.copy()
                    try_cost[des] = cand
                    _c, hp, viol = cost(comps, try_cost, nets, box)
                    if not viol and (best is None or hp < best[0]):
                        best = (hp, cand)
                y += step
        else:
            ys = (box[3] - margin - by2) if edge == "top" else (box[1] + margin - by1)
            span = (box[0] + margin, box[2] - margin - w)
            step = 50.0
            x = span[0]
            while x <= span[1]:
                for rot in (0, 90, 180, 270):
                    cand = (round((x - bx1) / SNAP) * SNAP, round(ys / SNAP) * SNAP, rot)
                    trial = out.copy()
                    trial[des] = cand
                    _c, hp, viol = cost(comps, trial, nets, box)
                    if not viol and (best is None or hp < best[0]):
                        best = (hp, cand)
                x += step
        if best is not None:
            out[des] = best[1]
            pinned.add(des)
    return out, pinned


def refine(comps, nets, box, place, passes: int = 6, seed: int = 7,
           fixed=("J1", "BT1")) -> dict:
    """合法邻域贪心精修：每一步都要求"零违规"，只吃能降 HPWL 的移动。

    为什么不用模拟退火：实测 80000 步退火会把 HPWL 从 29509 做到 33586 并留下
    9 处重叠——软罚一旦允许穿行，它就用"多绕线"去换"少重叠"，最后两头都不占。
    布局的可行域本来就不空（装箱初值 0 违规），所以只要坚持"合法才有资格被比较"，
    退化的解根本没机会出现。
    """
    rnd = random.Random(seed)
    by = {c.designator: c for c in comps}
    cur = dict(place)
    best_hp = geom.hpwl(comps, cur, nets)
    movable = [c.designator for c in comps if c.designator not in fixed]
    accepted = 0
    for _ in range(passes):
        rnd.shuffle(movable)
        for des in movable:
            c = by[des]
            base = cur[des]
            cands = [(base[0], base[1], (base[2] + d) % 360) for d in (90, 180, 270)]
            for dx in (-50, -25, -10, 0, 10, 25, 50):
                for dy in (-50, -25, -10, 0, 10, 25, 50):
                    if dx or dy:
                        cands.append((base[0] + dx, base[1] + dy, base[2]))
            for cand in cands:
                cur[des] = cand
                _c, hp, viol = cost(comps, cur, nets, box)
                if viol:
                    cur[des] = base      # 非法解必须立刻回退，否则会带着违规一路往下试
                    continue
                if hp < best_hp - 0.5:
                    best_hp = hp
                    base = cand
                    accepted += 1
                else:
                    cur[des] = base
    return {"place": cur, "hpwl": best_hp, "accepted": accepted}


def report(comps, place, box, nets) -> dict:
    c, hp, viol = cost(comps, place, nets, box)
    bbs = {k: [round(v, 1) for v in comp.bbox_abs(*place[k])] for k, comp in
           ((comp.designator, comp) for comp in comps)}
    used = sum((b[2] - b[0]) * (b[3] - b[1]) for b in bbs.values())
    return {
        "cost": round(c, 1), "hpwl": hp,
        "violations": viol,
        "outside": [v[1] for v in viol if v[0] == "out"],
        "overlaps": [v[1:3] for v in viol if v[0] == "overlap"],
        "utilization": round(used / ((box[2] - box[0]) * (box[3] - box[1])), 3),
        "bbox": bbs,
    }


def main() -> int:
    src = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "runs" / "pcb_state.json"
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "runs" / "pcb_place.json"
    iters = int(sys.argv[3]) if len(sys.argv) > 3 else 40000
    comps = geom.load(src)
    nets = geom.nets_of(comps)
    box = pick_box(comps)
    seed_place = shelf_pack(comps, box)
    pinned_place, pinned = pin_edges(comps, nets, box, seed_place)
    r0 = report(comps, pinned_place, box, nets)
    r = refine(comps, nets, box, pinned_place, fixed=("J1", "BT1") + tuple(pinned))
    place = r["place"]
    rep = report(comps, place, box, nets)
    payload = {
        "box": [round(v, 1) for v in box],
        "place": {k: [round(v[0], 1), round(v[1], 1), v[2]] for k, v in place.items()},
        "report": {k: v for k, v in rep.items() if k != "bbox"},
        "bbox": rep["bbox"],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"板框 {(box[2]-box[0])/39.37:.1f} x {(box[3]-box[1])/39.37:.1f} mm  ({box[2]-box[0]:.0f} x {box[3]-box[1]:.0f} mil)")
    print(f"贴边钉定：{sorted(pinned)}")
    print(f"装箱+贴边初值：HPWL {r0['hpwl']}  重叠 {len(r0['overlaps'])}  出板 {len(r0['outside'])}  利用 {r0['utilization']}")
    print(f"精修结果：HPWL {rep['hpwl']}  重叠 {len(rep['overlaps'])}  出板 {len(rep['outside'])}  利用 {rep['utilization']}  接受 {r['accepted']} 步")
    for v in rep["violations"][:10]:
        print("  违规", v)
    print("→", out)
    return 0 if not rep["violations"] else 2


if __name__ == "__main__":
    raise SystemExit(main())




