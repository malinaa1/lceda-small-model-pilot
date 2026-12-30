# -*- coding: utf-8 -*-
"""eval/run_holdout.py —— 在锁定 holdout 上评测任意一个「候选系统」

设计原则：评审对象无关。云端大模型、官方 AI 画板、我们的 adapter、底座模型，
都用同一份契约提交结果，再由这里统一打分，保证可比。

契约（每个候选系统一个目录）：
  eval/runs/<name>/
    run.json                     {"system": "...", "model": "...", "ts": "...", "tool_json_valid": 1.0}
    <holdout_uuid>.json          该题产出的板子指纹（字段同 fingerprints_v4.jsonl 一条记录）
                                 至少含 tracks / vias / components / pours / poured /
                                 angle_ok_ratio / seg_p50 / w_p50 / w_p90 / len_by_layer /
                                 copper_layers；若有 drc 字段则计入 DRC 指标

用法：
  python eval/run_holdout.py --run oracle          # 用参考板自评（校验管线）
  python eval/run_holdout.py --run cloud_deepseek  # 评某个候选
  python eval/run_holdout.py --run oracle --round 1  # 同时写入 round1.json 供闭环门禁读取
"""
import argparse
import json
import statistics as st
import time
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from scorer import load, corpus_stats, engineering_score, netlist_metrics  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
HOLDOUT = ROOT / "eval/holdout.json"
RUNS = ROOT / "eval/runs"
REPORTS = ROOT / "eval/reports"


def read_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True, help="eval/runs 下的候选目录名，或 oracle 表示用参考板自评")
    ap.add_argument("--round", type=int, default=0, help="写入 eval/reports/roundN.json")
    a = ap.parse_args()

    hold = read_json(HOLDOUT)
    if not hold:
        print("没有 holdout 锁：先 python eval/build_holdout.py")
        return 1

    corpus = load()
    stats = corpus_stats(corpus)
    by_uuid = {r["uuid"]: r for r in corpus}

    run_dir = RUNS / a.run
    if a.run == "oracle" or not run_dir.exists():
        mode = "oracle"
        meta = {"system": "oracle(参考板自评)", "tool_json_valid": 1.0}
        print("[warn] 未找到 %s，退回 oracle 自评（只用于校验管线，不代表任何模型成绩）" % run_dir)
    else:
        mode = "run"
        meta = read_json(run_dir / "run.json", {}) or {}

    per_task = []
    for it in hold["items"]:
        u = it["uuid"]
        if mode == "oracle":
            rec = by_uuid.get(u, {})
        else:
            rec = read_json(run_dir / (u + ".json"), {}) or {}
        if not rec:
            per_task.append({"uuid": u, "name": it["name"], "status": "missing", "score": 0.0})
            continue
        sc, detail = engineering_score(rec, stats)
        row = {
            "uuid": u,
            "name": it["name"],
            "status": "ok",
            "score": sc,
            "layers": rec.get("copper_layers"),
            "tracks": rec.get("tracks"),
            "drc": rec.get("drc"),
            "weak": sorted(detail.items(), key=lambda kv: kv[1])[:2],
        }
        per_task.append(row)

    ok = [t for t in per_task if t["status"] == "ok"]
    scores = [t["score"] for t in ok]
    drcs = [t["drc"] for t in per_task if isinstance(t.get("drc"), int)]

    result = {
        "system": meta.get("system", a.run),
        "mode": mode,
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "n_tasks": len(hold["items"]),
        "n_done": len(ok),
        "pass_rate": round(len([t for t in ok if t.get("drc") == 0]) / max(1, len(ok)), 3) if drcs else None,
        "score": round(st.mean(scores), 1) if scores else 0.0,
        "score_min": min(scores) if scores else None,
        "drc": round(st.mean(drcs), 1) if drcs else None,
        "tool_json_valid": meta.get("tool_json_valid"),
        "per_task": per_task,
    }

    REPORTS.mkdir(parents=True, exist_ok=True)
    tag = a.run
    (REPORTS / ("%s.json" % tag)).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.round:
        (REPORTS / ("round%d.json" % a.round)).write_text(
            json.dumps({"score": result["score"], "tool_json_valid": result["tool_json_valid"] or 1.0,
                        "drc": result["drc"] if result["drc"] is not None else 9999,
                        "pass_rate": result["pass_rate"], "system": result["system"]},
                       ensure_ascii=False, indent=2), encoding="utf-8")

    print("系统：%s（%s）" % (result["system"], mode))
    print("题数 %d，完成 %d" % (result["n_tasks"], result["n_done"]))
    print("工程分 %.1f（最低 %s）｜ DRC %s ｜ 工具合法率 %s ｜ 零DRC率 %s"
          % (result["score"], result["score_min"], result["drc"], result["tool_json_valid"], result["pass_rate"]))
    print("\n分题：")
    for t in sorted(ok, key=lambda x: -x["score"])[:12]:
        print("  %-30s %6.1f  %s" % (t["name"][:28], t["score"], ",".join("%s=%.2f" % kv for kv in t["weak"])))
    print("\n→ %s" % (REPORTS / ("%s.json" % tag)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
