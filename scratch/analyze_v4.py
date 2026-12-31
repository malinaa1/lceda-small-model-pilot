# -*- coding: utf-8 -*-
"""分析 v4 数据集（data/oshwhub/fingerprints_v4.jsonl），产出 reports/v4_dataset_report.md"""
import json, statistics as st
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
SRC = ROOT / "data/oshwhub/fingerprints_v4.jsonl"
OUT = ROOT / "reports/v4_dataset_report.md"

recs = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
ok = [r for r in recs if r.get("ok")]
sch_only = [r for r in ok if r.get("sch_only")]
pcb = [r for r in ok if not r.get("sch_only")]
with_tr = [r for r in pcb if (r.get("tracks") or 0) > 0]
empty_pcb = [r for r in pcb if not (r.get("tracks") or 0)]
fails = [r for r in recs if not r.get("ok")]


def med(a, k):
    v = [r[k] for r in a if isinstance(r.get(k), (int, float))]
    return round(st.median(v), 1) if v else None


def mean(a, k):
    v = [r[k] for r in a if isinstance(r.get(k), (int, float))]
    return round(st.mean(v), 2) if v else None


L = []
w = L.append
w("# 开源广场成品板数据集 v4 分析报告")
w("")
w("数据源：`data/oshwhub/fingerprints_v4.jsonl`（380 条，其中成功率 98.7%）")
w("")
w("## 1. 总览")
w("")
w("| 项 | 数量 |")
w("|---|---|")
w("| 总记录 | %d |" % len(recs))
w("| 成功 | %d |" % len(ok))
w("| 仅原理图（无 PCB） | %d |" % len(sch_only))
w("| 有 PCB 记录 | %d |" % len(pcb))
w("| 有走线 PCB | %d |" % len(with_tr))
w("| PCB 为空（0 走线） | %d |" % len(empty_pcb))
w("| 失败 | %d |" % len(fails))
w("| 带原理图网表元件 | %d |" % sum(1 for r in ok if r.get("sch_components")))
w("")
w("## 2. 按铜层数分层")
w("")
w("| 铜层 | 数量 | 走线中位 | 过孔中位 | 总长(mil)中位 | 焊盘中位 | 45°合规均值 | 线宽p50中位 | 有网表 | 铺铜全填 |")
w("|---|---|---|---|---|---|---|---|---|---|")
by = defaultdict(list)
for r in with_tr:
    by[r.get("copper_layers")].append(r)
for layer in sorted(by, key=lambda x: (x is None, x)):
    a = by[layer]
    full = sum(1 for r in a if r.get("pours") and r.get("poured") == r.get("pours"))
    hasnet = sum(1 for r in a if r.get("sch_components"))
    w("| %s | %d | %s | %s | %s | %s | %s | %s | %d | %d |" % (
        layer, len(a), med(a, "tracks"), med(a, "vias"), med(a, "total_len_mil"),
        med(a, "pads"), mean(a, "angle_ok_ratio"), med(a, "w_p50"), hasnet, full))
w("")
w("## 3. 质量异常")
w("")
ang = [r for r in with_tr if r.get("angle_ok_ratio") is not None]
low_ang = [r for r in ang if r["angle_ok_ratio"] < 0.9]
w("- 45°合规率 < 0.9（含弧线/任意角走线）：**%d** 块（占 %.1f%%）" % (len(low_ang), 100 * len(low_ang) / max(1, len(ang))))
bad_pour = [r for r in with_tr if (r.get("pours") or 0) > 0 and (r.get("poured") or 0) < (r.get("pours") or 0)]
w("- 有铺铜但未全填的：**%d** 块" % len(bad_pour))
no_pour = [r for r in with_tr if (r.get("pours") or 0) == 0]
w("- 完全没有铺铜的：**%d** 块" % len(no_pour))
no_net = [r for r in with_tr if not r.get("sch_components")]
w("- 有 PCB 但没抓到网表的：**%d** 块" % len(no_net))
no_comp = [r for r in with_tr if not (r.get("components") or 0)]
w("- 有走线但器件数为 0（纯线条板/导入异常）：**%d** 块" % len(no_comp))
w("- 无层叠信息：**%d** 块" % sum(1 for r in with_tr if not r.get("stackup")))
w("")
w("低合规（<0.9）样例：")
for r in sorted(low_ang, key=lambda x: x["angle_ok_ratio"])[:8]:
    w("- %.3f  %s（%s层，%s走线）" % (r["angle_ok_ratio"], r["name"][:30], r.get("copper_layers"), r.get("tracks")))
w("")
w("## 4. 规模分布（有走线 PCB）")
w("")
tr = sorted(r["tracks"] for r in with_tr)
w("- 走线数：p10=%d  p25=%d  p50=%d  p75=%d  p90=%d  max=%d" % (
    tr[int(len(tr) * .1)], tr[int(len(tr) * .25)], tr[len(tr) // 2], tr[int(len(tr) * .75)], tr[int(len(tr) * .9)], tr[-1]))
ln = sorted(r["total_len_mil"] for r in with_tr if r.get("total_len_mil") is not None)
w("- 总走线长(mil)：p10=%d  p50=%d  p90=%d  max=%d" % (ln[int(len(ln) * .1)], ln[len(ln) // 2], ln[int(len(ln) * .9)], ln[-1]))
wp = [r["w_p50"] for r in with_tr if r.get("w_p50")]
w("- 线宽 p50 分布：%s" % Counter([round(x) for x in wp]).most_common(10))
w("- 网表字节：p50=%d  max=%d" % (st.median([r["netlist_bytes"] for r in with_tr if r.get("netlist_bytes")]) or 0,
                                    max([r["netlist_bytes"] or 0 for r in with_tr])))
w("")
w("Top 15 最大板（按走线数）：")
w("")
w("| 排名 | 工程 | 层 | 走线 | 过孔 | 总长mil | 器件 | 网表元件 | 45°合规 |")
w("|---|---|---|---|---|---|---|---|---|")
for i, r in enumerate(sorted(with_tr, key=lambda x: -x["tracks"])[:15], 1):
    w("| %d | %s | %s | %d | %d | %d | %d | %s | %s |" % (
        i, r["name"][:26].replace("|", "/"), r.get("copper_layers"), r["tracks"], r.get("vias") or 0,
        r.get("total_len_mil") or 0, r.get("components") or 0, r.get("sch_components") or "-", r.get("angle_ok_ratio")))
w("")
w("## 5. 训练可用分档")
w("")
w("| 分档 | 条件 | 数量 |")
w("|---|---|---|")
tiers = [
    ("A 复杂多层", "≥4层 且 走线≥200 且 带网表", lambda r: (r.get("copper_layers") or 0) >= 4 and r["tracks"] >= 200 and r.get("sch_components")),
    ("B 标准双层", "2层 且 走线≥100 且 带网表", lambda r: r.get("copper_layers") == 2 and r["tracks"] >= 100 and r.get("sch_components")),
    ("C 小型/简单", "其余有走线", lambda r: True),
]
rest = with_tr[:]
for nm, cond, f in tiers:
    sel = [r for r in rest if f(r)]
    rest = [r for r in rest if not f(r)]
    w("| %s | %s | %d |" % (nm, cond, len(sel)))
w("")
w("## 6. 结论/下一步建议")
w("")
a_cnt = sum(1 for r in with_tr if (r.get("copper_layers") or 0) >= 4 and r["tracks"] >= 200 and r.get("sch_components"))
w("1. 4 层及以上 %d 块，其中 ≥200 走线且带网表的复杂板 **%d** 块——可作为「先 2 层后多层」里多层训练/评测的主力。" % (
    sum(1 for r in with_tr if (r.get("copper_layers") or 0) >= 4), a_cnt))
w("2. 全量铺铜填充率 %d/%d，铺铜类样本可信度较高；%d 块存在未填/无铺铜，需单独标注。" % (
    sum(1 for r in with_tr if r.get("pours") and r.get("poured") == r.get("pours")), len(with_tr), len(bad_pour) + len(no_pour)))
w("3. 缺少的：每块板的图层截图（Top/Bottom 走线层 PNG）尚未生成；网表只存了统计未存实体。")
w("4. 走线宽度、45°合规、过孔数等已是可回归数字指标，可直接喂给评分器/统计基线。")

OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
