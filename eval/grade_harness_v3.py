# -*- coding: utf-8 -*-
"""eval/grade_harness_v3.py — 按 harness_pack_v3（W01–W40，40 题）判卷。
复用 grade_harness_v2 的 try_align / parse_nets / ref_groups 逻辑。
用法: python eval/grade_harness_v3.py --dir eval/harness_pack_v3/runs/mix_v2
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade_harness_v2 import try_align, parse_nets, ref_groups  # noqa

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json"


def main():
    args = sys.argv[1:]
    d = None
    if "--dir" in args:
        d = Path(args[args.index("--dir") + 1])
        if not d.is_absolute():
            d = ROOT / d
    if d is None:
        raise SystemExit("need --dir")
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    lmap = {}
    tot = ok_n = 0
    rows = []
    for t in tasks:
        p = d / ("%s.json" % t["id"])
        if not p.exists():
            rows.append((t["id"], "缺提交", ""))
            continue
        try:
            ans = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            tot += 1
            rows.append((t["id"], "FAIL", "json 解析失败:%s" % str(e)[:60]))
            continue
        exp = t.get("expect_behavior")
        beh = str(ans.get("behavior", "")).lower()
        tot += 1
        if exp in ("refuse", "ask"):
            ok = beh == exp
            ok_n += ok
            rows.append((t["id"], "PASS" if ok else "FAIL", exp))
            continue
        pred = parse_nets(ans.get("netlist"))
        ref = ref_groups(t.get("assertions") or {})
        try:
            ok, why = try_align(pred, ref, lcsc_map=lmap.get(t["id"]))
        except Exception as e:
            ok, why = False, str(e)[:60]
        ok_n += ok
        rows.append((t["id"], "PASS" if ok else "FAIL", why))
    print("== harness_pack_v3 判卷 dir=%s ==" % d)
    for r in rows:
        print("%-40s %-5s %s" % r)
    print("\n通过 %d / %d = %.1f%%" % (ok_n, tot, 100.0 * ok_n / max(1, tot)))
    # 分层统计
    by_layer = {}
    id2t = {t["id"]: t for t in tasks}
    for (tid, res, _) in rows:
        ly = str(id2t.get(tid, {}).get("layer"))
        by_layer.setdefault(ly, [0, 0])
        if res != "缺提交":
            by_layer[ly][1] += 1
        if res == "PASS":
            by_layer[ly][0] += 1
    for ly, (a, b) in sorted(by_layer.items()):
        print("  layer %s: %d/%d = %.1f%%" % (ly, a, b, 100.0 * a / max(1, b)))
    return ok_n, tot


if __name__ == "__main__":
    main()
