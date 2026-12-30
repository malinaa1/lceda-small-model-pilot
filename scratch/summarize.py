# -*- coding: utf-8 -*-
"""跑完自动出汇总：按品类统计 45°合规、转角密度、过孔密度、铺铜填充率。"""
import json, statistics as st
from collections import defaultdict
P = "data/oshwhub/fingerprints_client.jsonl"

def pct(v, p):
    if not v: return None
    s = sorted(v); return round(s[min(len(s)-1, int(round(p*(len(s)-1))))], 2)

recs = [json.loads(l) for l in open(P, encoding="utf-8") if l.strip()]
ok = [r for r in recs if r.get("ok") and (r.get("tracks") or 0) > 0]
bad = [r for r in recs if not r.get("ok")]
by = defaultdict(list)
for r in ok: by[r.get("cat") or "其他"].append(r)
print(f"总计 {len(recs)} 条，可用 {len(ok)}，失败 {len(bad)}")
print(f"{'品类':10s}{'n':>4s}{'45°均值':>9s}{'转角/千':>9s}{'段长p50':>9s}{'过孔/板':>9s}{'铺铜填充率':>10s}")
for cat, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
    a45 = [x["angle_ok_ratio"] for x in rs if x.get("angle_ok_ratio") is not None]
    turn = []
    for x in rs:
        tl = x.get("total_len_mil") or 0
        if tl > 0 and x.get("angle_bad") is not None:
            turn.append(x["angle_bad"] * 1000.0 / tl)
    seg = [x["seg_p50"] for x in rs if x.get("seg_p50")]
    via = [x.get("vias") or 0 for x in rs]
    pr = [(x.get("poured") or 0) / x["pours"] for x in rs if (x.get("pours") or 0) > 0]
    print(f"{cat:10s}{len(rs):4d}{(st.mean(a45) if a45 else 0):9.3f}{(st.mean(turn) if turn else 0):9.2f}{(st.median(seg) if seg else 0):9.1f}{(st.median(via) if via else 0):9.0f}{(st.mean(pr) if pr else 0):10.3f}")
if bad:
    from collections import Counter
    c = Counter((r.get("stage") or "?") for r in bad)
    print("失败分布:", dict(c))
