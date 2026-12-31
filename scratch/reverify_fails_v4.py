# -*- coding: utf-8 -*-
"""复验之前 5 条 no_pcb_no_net 失败样本；仍失败的移入 quarantine_v4.jsonl 并从主数据集删除"""
import json, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import batch_v4_pro as B

OUT = B.OUT
Q = OUT.parent / "quarantine_v4.jsonl"
QFAIL = OUT.parent / "quarantine_fail_v4.jsonl"

recs = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
idx = [i for i, r in enumerate(recs) if not r.get("ok")]
print("待复验失败样本：%d" % len(idx), flush=True)
B.new_session(); B.warm()
remove, fixed = [], []
for i in idx:
    old = recs[i]
    new = B.dissect(old["uuid"], old.get("name", ""), old.get("cat", ""))
    print("\n==", old.get("name", "")[:30], "==", flush=True)
    print("  old: stage=%s err=%s" % (old.get("stage"), old.get("err")), flush=True)
    print("  new: ok=%s stage=%s err=%s tracks=%s comps=%s sch=%s" % (
        new.get("ok"), new.get("stage"), new.get("err"), new.get("tracks"), new.get("components"), new.get("sch_components")), flush=True)
    if new.get("ok"):
        new["cat"] = old.get("cat", "")
        recs[i] = new
        fixed.append(new)
    else:
        old["_quarantine"] = True
        old["_quarantine_reason"] = "复验仍失败：" + str(new.get("stage")) + " " + str(new.get("err"))[:80]
        remove.append(old)

recs = [r for r in recs if not r.get("_quarantine")]
with open(OUT, "w", encoding="utf-8") as fp:
    for r in recs:
        fp.write(json.dumps(r, ensure_ascii=False) + "\n")
with open(QFAIL, "a", encoding="utf-8") as fp:
    for r in remove:
        fp.write(json.dumps(r, ensure_ascii=False) + "\n")
print("\n复验修复 %d 条，仍失败移出 %d 条；主数据集剩 %d 条" % (len(fixed), len(remove), len(recs)), flush=True)
