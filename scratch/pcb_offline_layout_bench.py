"""离线布局质量→布线结果对比实验（纯 CPU 离线，不碰 EDA，不占画布）：
对 runs/pcb_state*.json 去重后的不同布局快照，在固定标准板框 box=(0,-2400,3300,0) 下，
清掉旧走线后跑 pcb.route.route() 离线 A*+MST+45° 布线，输出布局指标与布线指标的关联数据。
每块板独立子进程 + 120s 超时保护，进程设 BELOW_NORMAL_PRIORITY_CLASS 不影响前台原理图采集。
"""
from __future__ import annotations

import glob
import hashlib
import json
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = sys.executable
BOX = (0.0, -2400.0, 3300.0, 0.0)


def pads_of(c):
    out = []
    for p in c.get("pads") or []:
        if p.get("net"):
            out.append({"x": float(p["x"]), "y": float(p["y"]), "net": str(p["net"]),
                        "w": p.get("w"), "h": p.get("h")})
    return out


def layout_stats(st: dict) -> dict:
    comps = st.get("components") or []
    xs = [float(c["x"]) for c in comps]
    ys = [float(c["y"]) for c in comps]
    bbox_w = max(xs) - min(xs) if xs else 0
    bbox_h = max(ys) - min(ys) if ys else 0
    # 各网络 MST 预估飞线总长（Kruskal 朴素 Prim）
    nets: dict[str, list[tuple[float, float]]] = {}
    for c in comps:
        for p in pads_of(c):
            nets.setdefault(p["net"], []).append((p["x"], p["y"]))
    mst_len = 0.0
    for n, pts in nets.items():
        if n == "GND" or len(pts) < 2:
            continue
        used = [pts[0]]
        rem = pts[1:]
        while rem:
            best_d, best_i = float("inf"), 0
            for ui in used:
                for ri, rp in enumerate(rem):
                    d = abs(ui[0] - rp[0]) + abs(ui[1] - rp[1])
                    if d < best_d:
                        best_d, best_i = d, ri
            mst_len += best_d
            used.append(rem.pop(best_i))
    return {"comp_count": len(comps), "bbox_w": round(bbox_w, 1), "bbox_h": round(bbox_h, 1),
            "mst_len_non_gnd": round(mst_len, 1)}


def run_one(state_path: str, out_path: str):
    sys.path.insert(0, str(ROOT))
    from pcb.route import route
    st = json.loads(Path(state_path).read_text(encoding="utf-8"))
    st = json.loads(json.dumps(st, ensure_ascii=False))
    st["tracks"] = []
    st["vias"] = []
    lst = layout_stats(st)
    t0 = time.time()
    out = route(st, BOX)
    dt = time.time() - t0
    segs = out.get("segments") or []
    total_len = 0.0
    n45 = 0
    for s in segs:
        x1, y1, x2, y2 = float(s[2]), float(s[3]), float(s[4]), float(s[5])
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        total_len += math.hypot(dx, dy)
        if dx < 1e-3 or dy < 1e-3 or abs(dx - dy) < 1.0:
            n45 += 1
    res = {
        "state_file": Path(state_path).name,
        "layout": lst,
        "route": {
            "seconds": round(dt, 1),
            "failed_count": len(out.get("failed") or []),
            "failed_nets": sorted({f["net"] for f in (out.get("failed") or [])}),
            "seg_count": len(segs),
            "via_count": len(out.get("vias") or []),
            "bridged_count": len(out.get("bridged") or []),
            "total_track_len": round(total_len, 1),
            "angle45_ok_ratio": round(n45 / len(segs), 4) if segs else 1.0,
        },
    }
    Path(out_path).write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))


def main():
    if "--one" in sys.argv:
        i = sys.argv.index("--one")
        run_one(sys.argv[i + 1], sys.argv[i + 2])
        return 0

    out_dir = ROOT / "runs" / "pcb_offline_bench"
    out_dir.mkdir(parents=True, exist_ok=True)
    uniq = {}
    for f in sorted(glob.glob(str(ROOT / "runs" / "pcb_state*.json"))):
        try:
            st = json.loads(Path(f).read_text(encoding="utf-8"))
        except Exception:
            continue
        comps = st.get("components") or []
        if len(comps) < 5:
            continue
        sig = hashlib.md5(json.dumps(sorted(
            [(c.get("designator"), round(float(c.get("x") or 0), 1), round(float(c.get("y") or 0), 1), int(c.get("rotation") or 0))
             for c in comps]), ensure_ascii=False).encode()).hexdigest()[:10]
        if sig not in uniq:
            uniq[sig] = f

    items = sorted(uniq.items())
    report_p = ROOT / "reports" / "pcb_offline_layout_bench.jsonl"
    rows = []
    for idx, (sig, sp) in enumerate(items, 1):
        single_out = out_dir / f"{sig}.json"
        t0 = time.time()
        print(f"[{idx}/{len(items)}] {Path(sp).name} sig={sig} ...", flush=True)
        try:
            proc = subprocess.run([PY, "-u", __file__, "--one", sp, str(single_out)],
                                  cwd=str(ROOT), capture_output=True, text=True, timeout=120,
                                  creationflags=0x00004000)  # BELOW_NORMAL_PRIORITY_CLASS
            if single_out.exists():
                r = json.loads(single_out.read_text(encoding="utf-8"))
                r["sig"] = sig
                rows.append(r)
                with report_p.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(f"  -> failed={r['route']['failed_count']} vias={r['route']['via_count']} "
                      f"len={r['route']['total_track_len']} dt={r['route']['seconds']}s (wall {time.time()-t0:.0f}s)", flush=True)
            else:
                print(f"  -> 子进程未产出: rc={proc.returncode} err={(proc.stderr or '')[-200:]}", flush=True)
        except subprocess.TimeoutExpired:
            print(f"  -> 超时 120s 跳过 {sp}", flush=True)

    # 按 failed_count 升序、走线总长升序排最优布局
    rows.sort(key=lambda r: (r["route"]["failed_count"], r["route"]["total_track_len"]))
    summary = {
        "box": BOX,
        "total_layouts": len(rows),
        "top5_best_layouts": rows[:5],
        "worst5_layouts": rows[-5:] if len(rows) >= 5 else rows,
        "correlation_note": "failed_count 越少、total_track_len 越短、via_count 越少则布局越优（固定板框与同一布线器公平对比）",
    }
    (ROOT / "reports" / "pcb_offline_layout_bench_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("ALL DONE", json.dumps({"total": len(rows), "top1": rows[0] if rows else None}, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
