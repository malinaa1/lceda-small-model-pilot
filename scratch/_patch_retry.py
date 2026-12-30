import io, json, re
p = "actions/scripts/pcb_stats_v2.js"
s = open(p, encoding="utf-8").read()
s = s.replace("    if (t && /pcb/i.test(t)) cands.push(v.uuid);",
              "    if (t && /pcb/i.test(t)) cands.push(v.uuid);\n    else if (typeof v.uuid === 'string' && !/sch|原理图|schematic/i.test(t)) cands.push(v.uuid);")
if "cands = [];\n" in s and "cands = cands.filter" not in s:
    s = s.replace("let tried = []", "cands = cands.filter(function(x, i){ return cands.indexOf(x) === i; });\nlet tried = []")
open(p, "w", encoding="utf-8").write(s)
print("js 已补 fallback")

f = "data/oshwhub/fingerprints_client.jsonl"
keep, drop = [], []
for ln in open(f, encoding="utf-8"):
    r = json.loads(ln)
    if r.get("ok") or "没有权限" in str(r.get("err")):
        keep.append(ln)
    else:
        drop.append(r.get("name", "")[:16])
open(f, "w", encoding="utf-8").writelines(keep)
print("保留", len(keep), "条；清掉可重试失败", len(drop), "条:", drop[:6])
