# -*- coding: utf-8 -*-
"""loop/train_eval_loop.py —— 训练→测试→门禁→继续/回滚 的自主闭环

一轮做的事：
  1. prepare  生成训练清单（排除 holdout，写 manifests/train_roundN.json）
  2. train    调用训练脚本（默认 loop/train_stub.py，可换成真实训练）
  3. eval     跑 holdout，产出 eval/reports/roundN.json
  4. gate     三条硬门禁
        a) 工具调用合法率 == 1.000
        b) holdout 工程分 不低于上轮（容差 1.0）
        c) 真机 DRC 不高于上轮
     全过 → 存档 adapter_roundN，state 前进；否则回滚，记录失败原因
  5. 继续下一轮，直到轮数上限或连续失败上限

用法：
  python loop/train_eval_loop.py --rounds 3 --dry-run
  python loop/train_eval_loop.py --rounds 3
"""
import argparse
import json
import random
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data/oshwhub/fingerprints_v4.jsonl"
HOLDOUT = ROOT / "eval/holdout.json"
STATE = ROOT / "loop/state.json"
MANI = ROOT / "manifests"
REPORTS = ROOT / "eval/reports"
PY = r"D:\MOD\text\.venv\Scripts\python.exe"

GATES = {
    "tool_json_valid": 1.000,   # 必须 100%
    "score_tolerance": 1.0,     # holdout 分允许比上轮低 1 分
    "drc_must_not_rise": True,
}


def load_json(p, default=None):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(p, obj):
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    Path(p).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def prepare(round_no):
    """训练清单 = 语料 − holdout（这是防污染的唯一关口）"""
    hold = load_json(HOLDOUT, {}) or {}
    banned = {x["uuid"] for x in hold.get("items", [])}
    rows = []
    for ln in open(CORPUS, encoding="utf-8"):
        ln = ln.strip()
        if not ln:
            continue
        r = json.loads(ln)
        if r.get("ok") and r["uuid"] not in banned:
            rows.append({"uuid": r["uuid"], "name": r.get("name"), "cat": r.get("cat"),
                         "tracks": r.get("tracks"), "layers": r.get("copper_layers")})
    path = MANI / ("train_round%d.json" % round_no)
    save_json(path, {"round": round_no, "n": len(rows), "banned_holdout": len(banned), "items": rows})
    print("[prepare] 训练清单 %d 条（已排除 holdout %d 条）→ %s" % (len(rows), len(banned), path.name))
    return path


def train(round_no, dry):
    if dry:
        print("[train] dry-run：跳过真实训练，返回模拟指标")
        return {"loss": round(1.6 - 0.08 * round_no + random.uniform(-0.03, 0.03), 3), "steps": 400}
    stub = ROOT / "loop/train_stub.py"
    if not stub.exists():
        raise SystemExit("缺 loop/train_stub.py，无法训练")
    print("[train] 执行 %s ..." % stub.name)
    p = subprocess.run([PY, str(stub), "--round", str(round_no)], capture_output=True, text=True, encoding="utf-8")
    print(p.stdout[-800:])
    return {"returncode": p.returncode}


def evaluate(round_no, dry, prev):
    if dry:
        base = (prev or {}).get("score", 80.0)
        score = round(base + random.uniform(-2.5, 3.5), 1)
        res = {"score": score, "tool_json_valid": 1.0, "drc": max(0, (prev or {}).get("drc", 74) - random.randint(0, 6))}
    else:
        cmd = [PY, str(ROOT / "eval/run_holdout.py"), "--round", str(round_no)]
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        print(p.stdout[-800:])
        res = load_json(REPORTS / ("round%d.json" % round_no), {}) or {}
    REPORTS.mkdir(parents=True, exist_ok=True)
    save_json(REPORTS / ("round%d.json" % round_no), res)
    print("[eval] %s" % json.dumps(res, ensure_ascii=False))
    return res


def gate(res, prev):
    """三条硬门禁，任一不过即回滚。"""
    reasons = []
    tj = res.get("tool_json_valid")
    if tj is None or abs(float(tj) - 1.0) > 1e-6:
        reasons.append("工具调用合法率 %.3f != 1.000" % (float(tj or 0)))
    if prev:
        if res.get("score", 0) < prev.get("score", 0) - GATES["score_tolerance"]:
            reasons.append("holdout 分 %.1f 低于上轮 %.1f 超过容差" % (res.get("score", 0), prev.get("score", 0)))
        if res.get("drc", 0) > prev.get("drc", 0):
            reasons.append("真机 DRC %s 高于上轮 %s" % (res.get("drc"), prev.get("drc")))
    return (len(reasons) == 0), reasons


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--max-fail", type=int, default=2)
    a = ap.parse_args()

    if not HOLDOUT.exists():
        print("没有 holdout 锁，先跑：python eval/build_holdout.py")
        return 1

    st = load_json(STATE, {"history": [], "adapter": None}) or {"history": [], "adapter": None}
    fails = 0
    for rn in range(1, a.rounds + 1):
        prev = st["history"][-1] if st["history"] else None
        print("\n===== 第 %d 轮 =====" % rn)
        prepare(rn)
        tr = train(rn, a.dry_run)
        res = evaluate(rn, a.dry_run, prev)
        res["train"] = tr
        ok, reasons = gate(res, prev)
        res.update({"round": rn, "passed": ok, "reasons": reasons, "ts": time.strftime("%H:%M:%S")})
        st["history"].append(res)
        if ok:
            st["adapter"] = "adapter_round%d" % rn
            print("[gate] 通过 → 存档 %s，继续下一轮" % st["adapter"])
            fails = 0
        else:
            fails += 1
            print("[gate] 未通过 → 回滚到 %s，原因：%s" % (st["adapter"], "；".join(reasons)))
            if fails >= a.max_fail:
                print("连续 %d 轮未通过，停止并保留现场" % fails)
                save_json(STATE, st)
                return 2
        save_json(STATE, st)
    save_json(STATE, st)
    print("\n完成 %d 轮，当前 adapter=%s" % (a.rounds, st["adapter"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
