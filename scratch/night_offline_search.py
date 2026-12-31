# -*- coding: utf-8 -*-
"""夜间离线参数搜索器（纯 CPU，不占 EDA 画布）。
用法: python scratch/night_offline_search.py --round 1 --count 10
输出: runs/night_cands/r{round}_idx{k}.json + reports/night_offline_rounds.jsonl
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from pcb.route_v3_ripup import route_v3  # noqa: E402

OUT_DIR = ROOT / "runs" / "night_cands"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def build_configs(rnd: int, count: int) -> list[dict]:
    base_tiers = [
        {"VBAT": 1, "CHRG": 1, "VBUS": 3, "VBATS": 0, "V3V3": 0},
        {"VBAT": 1, "CHRG": 0, "VBUS": 3, "VBATS": 0, "V3V3": 0, "PROG": 1},
        {"VBAT": 0, "CHRG": 1, "VBUS": 2, "VBATS": 1, "V3V3": 0},
        {"VBAT": 2, "CHRG": 0, "VBUS": 1, "VBATS": 0, "V3V3": 1},
        {"VBAT": 1, "CHRG": 2, "VBUS": 1, "VBATS": 0, "V3V3": 0},
        {"VBAT": 0, "CHRG": 0, "VBUS": 2, "VBATS": 1, "V3V3": 0, "VREF": 1, "PROG": 2},
    ]
    configs = []
    for i in range(count):
        t = base_tiers[(rnd - 1 + i) % len(base_tiers)]
        cfg = {
            "tag": f"r{rnd}_c{i}",
            "tier_map": dict(t),
            "max_rounds": 6,
            "max_rips": 22 + (i % 3) * 6,
            "rip_pool_k": 3 + (i % 3),
            "strict_geom": False,
            "turn_cost": round([1.4, 1.8, 2.2][i % 3], 2),
            "via_cost": [6.0, 8.0, 10.0][i % 3],
            "alt_max": 5,
            "time_budget_s": 32.0,
            "prio_shuffle_seed": (rnd * 100 + i) if i >= 3 else None,
        }
        configs.append(cfg)
    return configs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--count", type=int, default=10)
    args = ap.parse_args()

    st = json.loads((ROOT / "runs/pcb_state_b2_v3clean.json").read_text(encoding="utf-8"))
    box = [210, 215.1, 3240, 1134.9]
    results = []
    for i, kw in enumerate(build_configs(args.round, args.count)):
        tag = kw.pop("tag")
        t0 = time.time()
        try:
            r = route_v3(st, box, **kw)
            stt = r["stats"]
            out_path = OUT_DIR / f"r{args.round}_idx{i}_{tag}.json"
            out_path.write_text(json.dumps({"segments": r["segments"], "vias": r["vias"]}, ensure_ascii=False), encoding="utf-8")
            rec = {
                "round": args.round, "idx": i, "tag": tag, "routesFile": str(out_path),
                "kw": dict(kw, tag=tag), "stats": stt,
            }
        except Exception as e:
            rec = {"round": args.round, "idx": i, "tag": tag, "kw": dict(kw, tag=tag), "error": str(e)[:200], "stats": {"failedCount": 999}}
        results.append(rec)
        with open(ROOT / "reports" / "night_offline_rounds.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(f"[r{args.round} #{i}] predUnconn={rec['stats'].get('predUnconnNonGnd')} failed={rec['stats'].get('failedCount')} byNet={rec['stats'].get('failedByNet')} "
              f"45={rec['stats'].get('angle45Ratio')} vias={rec['stats'].get('viaCount')} t={round(time.time()-t0,1)}s", flush=True)

    valid = [r for r in results if r.get("routesFile")]
    valid.sort(key=lambda r: (r["stats"].get("predUnconnNonGnd", 999), r["stats"].get("failedCount", 999), -r["stats"].get("angle45Ratio", 0), r["stats"].get("viaCount", 999)))
    summary = {"round": args.round, "best": valid[:3], "bestFailed": valid[0]["stats"].get("failedCount") if valid else 999}
    (ROOT / f"reports/night_offline_best_r{args.round}.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("BEST_SUMMARY", json.dumps({"bestFailed": summary["bestFailed"], "top": [str(Path(b['routesFile']).name) for b in valid[:3]]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
