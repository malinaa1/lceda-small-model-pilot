# -*- coding: utf-8 -*-
"""夜间单次真机实验执行器（由总控以子进程方式拉起并设墙钟超时）。
铁律：无论实验成功、失败还是中途抛异常，finally 里都把画布恢复成最优全连通板并保存。
用法：
  python scratch/night_trial_runner.py --mode trackA_pour --tag trackA_pour_r1
  python scratch/night_trial_runner.py --mode self --routes runs/cand.json --tag self_r1_0 --meta '{"kw":...}'
"""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

import night_board_ops as nb  # noqa: E402

TRIALS_LOG = ROOT / "reports" / "night_pcb_trials.jsonl"


def append_jsonl(path: Path, obj: dict):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", required=True, choices=["self", "trackA_pour"])
    ap.add_argument("--routes", default="")
    ap.add_argument("--tag", required=True)
    ap.add_argument("--meta", default="{}")
    args = ap.parse_args()

    meta = json.loads(args.meta)
    rec = {"tag": args.tag, "mode": args.mode, "startedAt": time.strftime("%Y-%m-%d %H:%M:%S"), "meta": meta}
    t0 = time.time()
    try:
        nb.clear_tracks_and_pours()
        if args.mode == "trackA_pour":
            rec["externalAutorouteUsed"] = True
            rec["engine"] = "official_native_full(COMPLETION)"
            rec["autoroute"] = nb.run_autoroute_full(timeout_s=240)
        else:
            rec["externalAutorouteUsed"] = False
            rec["engine"] = meta.get("engine", "pure_self_route_v3_ripup")
            data = json.loads(Path(args.routes).read_text(encoding="utf-8"))
            rec["applyResult"] = nb.apply_segments(data["segments"], data["vias"])
        rec["pour"] = nb.pour_gnd_direct()
        rec["metrics"] = nb.evaluate(args.tag, save=False)
    except Exception as e:
        import traceback
        rec["error"] = str(e)[:300]
        rec["traceback"] = traceback.format_exc()[-800:]
    finally:
        rec["elapsedSec"] = round(time.time() - t0, 1)
        # 恢复最优成品画布（实验数据已留在截图与 DRC JSON 中）
        try:
            rec["restoredBestBoard"] = nb.restore_best_board(f"{args.tag}_restored")
        except Exception as e:
            rec["restoreFailed"] = str(e)[:200]
        append_jsonl(TRIALS_LOG, rec)
        print("TRIAL_DONE", json.dumps({
            "tag": rec["tag"], "mode": rec["mode"], "metrics": rec.get("metrics"),
            "restored": (rec.get("restoredBestBoard") or {}).get("noConnNonGnd"),
        }, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
