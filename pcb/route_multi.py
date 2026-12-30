"""多起点布线：同一块板换几种"谁先布"的顺序，取最好的那版。

工程理由：顺序决定成败——GND 有 20 多个焊盘，先布它会把整块板的通道割成碎块，
后布它又会因为信号线封死而连不上。真实布线器是靠 rip-up & reroute 反复协商解决的，
这一步先用最便宜的办法（多起点 + 保留最优）把成功率拉起来，再把残余失败交给 repair。

评分口径（两个硬指标，都是 0 最好）：
  1) 未布通的 MST 边数
  2) 异网间距违例数
顺序：先比 1)，再比 2)，最后比总走线长度（短的好）。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pcb import repair as P  # noqa: E402
from pcb import route as R  # noqa: E402


def nets_of(state: dict) -> dict[str, list[tuple[float, float]]]:
    out: dict[str, list[tuple[float, float]]] = {}
    for c in state["components"]:
        for p in R.pads_of(c):
            if p["net"]:
                out.setdefault(p["net"], []).append((p["x"], p["y"]))
    return out


def span(pts: list[tuple[float, float]]) -> float:
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (max(xs) - min(xs)) + (max(ys) - min(ys))


def make_orders(state: dict) -> dict[str, dict[str, int]]:
    nn = nets_of(state)
    ids = sorted(nn)
    gnd = "GND"
    orders: dict[str, dict[str, int]] = {}
    orders["padcount_desc"] = {n: i for i, n in enumerate(sorted(ids, key=lambda n: (-len(nn[n]), n)))}
    orders["gnd_last"] = {n: i for i, n in enumerate(
        sorted(ids, key=lambda n: (n == gnd, -len(nn[n]), n)))}
    orders["span_desc"] = {n: i for i, n in enumerate(
        sorted(ids, key=lambda n: (len(nn[n]) <= 1, -span(nn[n]), n)))}
    orders["span_asc"] = {n: i for i, n in enumerate(
        sorted(ids, key=lambda n: (span(nn[n]), n)))}
    orders["signal_first"] = {n: i for i, n in enumerate(
        sorted(ids, key=lambda n: (n == gnd, span(nn[n]), -len(nn[n]), n)))}
    orders["short_first_gnd_last"] = {n: i for i, n in enumerate(
        sorted(ids, key=lambda n: (n == gnd, span(nn[n]), n)))}
    return orders


def total_len(segs) -> float:
    return sum(((s[4] - s[2]) ** 2 + (s[5] - s[3]) ** 2) ** 0.5 for s in segs)


def main() -> int:
    st_path = sys.argv[1] if len(sys.argv) > 1 else ROOT / "runs" / "pcb_state_v3b.json"
    place_path = sys.argv[2] if len(sys.argv) > 2 else ROOT / "runs" / "pcb_place_v3.json"
    dst = Path(sys.argv[3]) if len(sys.argv) > 3 else ROOT / "runs" / "pcb_route_best.json"
    state = json.loads(Path(st_path).read_text(encoding="utf-8"))
    box = tuple(json.loads(Path(place_path).read_text(encoding="utf-8"))["box"])
    all_nets = {p["net"] for c in state["components"] for p in R.pads_of(c) if p["net"]}

    orders = make_orders(state)
    best = None
    best_key = None
    rows = []
    for name, order in orders.items():
        for vc in (8.0, 4.0):
            R.VIA_COST = vc
            out = P.route_subset(state, box, all_nets, [], [], order_override=order)
            v = P.violations(out["segments"])
            key = (len(out["failed"]), len(v), round(total_len(out["segments"])))
            rows.append((name, vc, key[0], key[1], key[2], len(out["vias"])))
            print(f"{name:22s} via_cost={vc} 未布={key[0]:2d} 违例={key[1]:2d} 线长={key[2]:6d} 过孔={len(out['vias'])}", flush=True)
            if best_key is None or key < best_key:
                best, best_key, best_name = out, key, (name, vc)
    print("最优：", best_name, "未布", best_key[0], "违例", best_key[1], "线长", best_key[2])
    dst.write_text(json.dumps(best, ensure_ascii=False), encoding="utf-8")
    (dst.parent / "pcb_route_sweep.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    print("→", dst)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
