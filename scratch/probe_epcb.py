import json, collections
p = r"D:\MOD\LCEDA-PILOT\scratch\_bk_test\PCB\d22a434dc3984ebb872fe8db27093f82.epcb"
lines = open(p, encoding="utf-8").read().splitlines()
print("行数", len(lines))
c = collections.Counter()
samples = {}
bad = 0
for ln in lines:
    try:
        o = json.loads(ln)
    except Exception:
        bad += 1; continue
    k = o[0] if isinstance(o, list) else "DICT:" + str(o.get("type"))
    c[k] += 1
    samples.setdefault(k, ln[:220])
print("解析失败行", bad)
for k, v in c.most_common(25):
    print(f"{v:6d}  {k}")
    print("        ", samples[k][:200])
