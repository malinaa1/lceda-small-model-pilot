# -*- coding: utf-8 -*-
"""复验 v4 异常样本：重开工程重剖一次；仍异常则移出主数据集到 quarantine_v4.jsonl，正常则更新记录。"""
import json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import batch_v4_pro as B

OUT = B.OUT
Q = OUT.parent / "quarantine_v4.jsonl"
BAK = OUT.parent / "fingerprints_v4.jsonl.bak_before_reverify"

KEYS = ["全波段收音机", "HTXStudio单手键盘", "电子海洋", "泰山派ROS小车", "泰山派3M"]


def anomaly(r):
    if not r.get("ok"):
        return "not_ok:" + str(r.get("stage"))
    if r.get("sch_only"):
        return None
    a = r.get("angle_ok_ratio")
    if a is not None and a < 0.9:
        return "angle_ok=%.3f<0.9" % a
    if (r.get("tracks") or 0) > 100 and (r.get("vias") or 0) == 0:
        return "vias=0 但走线=%s" % r.get("tracks")
    if (r.get("pours") or 0) > 0 and (r.get("poured") or 0) == 0:
        return "pours=%s 但 poured=0" % r.get("pours")
    return None


recs = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
idx = [i for i, r in enumerate(recs) if any(k in (r.get("name") or "") for k in KEYS)]
print("命中待复验：", [(i, recs[i]["name"][:24]) for i in idx], flush=True)
if not BAK.exists():
    BAK.write_text(OUT.read_text(encoding="utf-8"), encoding="utf-8")

B.new_session(); B.warm()
bad, good = [], []
for i in idx:
    old = recs[i]
    t0 = time.time()
    new = B.dissect(old["uuid"], old.get("name", ""), old.get("cat", ""))
    an = anomaly(new)
    print("\n==", old["name"][:30], "==", flush=True)
    for k in ("ok", "stage", "tracks", "vias", "components", "pads", "pours", "poured", "copper_layers", "angle_ok_ratio", "sch_components"):
        if k in old or k in new:
            print("   %-14s old=%s  new=%s" % (k, old.get(k), new.get(k)), flush=True)
    print("   -> 判定:", "异常：" + an if an else "正常（复验通过）", "| 新耗时 %.1fs" % (time.time() - t0), flush=True)
    if an:
        new["_quarantine"] = True
        new["_quarantine_reason"] = an
        new["_prev"] = {k: old.get(k) for k in ("tracks", "vias", "pours", "poured", "angle_ok_ratio", "components")}
        bad.append(new)
    else:
        new["cat"] = old.get("cat", "")
        recs[i] = new
        good.append(new)

with open(OUT, "w", encoding="utf-8") as fp:
    for r in recs:
        fp.write(json.dumps(r, ensure_ascii=False) + "\n")
with open(Q, "a", encoding="utf-8") as fp:
    for r in bad:
        fp.write(json.dumps(r, ensure_ascii=False) + "\n")
print("\n复验通过 %d 条（已更新），仍异常 %d 条（移入 %s）" % (len(good), len(bad), Q), flush=True)
