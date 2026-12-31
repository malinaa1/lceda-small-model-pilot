# -*- coding: utf-8 -*-
"""从 v4 指纹 + 已导出网表实体统计「工程师布线规则先验」，产出给评分器/奖励函数用的分位阈值。
输出：reports/wiring_prior_v4.md  reports/wiring_prior_v4.json
"""
import json, os, re, statistics as st, sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
D = ROOT / "data/oshwhub"
FP = D / "fingerprints_v4.jsonl"
IDX = D / "assets_index.jsonl"
ASSETS = D / "assets"
OUT_MD = ROOT / "reports/wiring_prior_v4.md"
OUT_JSON = ROOT / "reports/wiring_prior_v4.json"


def pct(arr, p):
    if not arr:
        return None
    a = sorted(arr)
    i = min(len(a) - 1, max(0, int(round(p * (len(a) - 1)))))
    return a[i]


def num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


recs = [json.loads(l) for l in open(FP, encoding="utf-8") if l.strip()]
ok = [r for r in recs if r.get("ok")]
pcb = [r for r in ok if (r.get("tracks") or 0) > 0]
idx = {}
if IDX.exists():
    for l in open(IDX, encoding="utf-8"):
        if l.strip():
            r = json.loads(l)
            if r.get("ok"):
                idx[r["uuid"]] = r

# ---------- 1) 分组 ----------
def grp(r):
    c = r.get("copper_layers") or 0
    if c >= 6:
        return "6层+"
    if c == 4:
        return "4层"
    if c == 2:
        return "2层"
    return "其他/仅原理图"


groups = defaultdict(list)
for r in pcb:
    groups[grp(r)].append(r)


def metrics(a):
    m = {}
    tr = [r["tracks"] for r in a]
    m["n"] = len(a)
    m["tracks"] = {"p10": pct(tr, .1), "p50": pct(tr, .5), "p90": pct(tr, .9)}
    m["vias"] = {"p10": pct([r.get("vias") or 0 for r in a], .1), "p50": pct([r.get("vias") or 0 for r in a], .5), "p90": pct([r.get("vias") or 0 for r in a], .9)}
    ratio = [(r.get("vias") or 0) / r["tracks"] for r in a if r["tracks"]]
    m["via_per_track"] = {"p10": round(pct(ratio, .1), 3), "p50": round(pct(ratio, .5), 3), "p90": round(pct(ratio, .9), 3)}
    if any(num(r.get("components")) and r.get("components") for r in a):
        tpc = [r["tracks"] / r["components"] for r in a if r.get("components")]
        m["tracks_per_component"] = {"p10": round(pct(tpc, .1), 1), "p50": round(pct(tpc, .5), 1), "p90": round(pct(tpc, .9), 1)}
    tpp = [r["tracks"] / r["pads"] for r in a if r.get("pads")]
    if tpp:
        m["tracks_per_pad"] = {"p10": round(pct(tpp, .1), 2), "p50": round(pct(tpp, .5), 2), "p90": round(pct(tpp, .9), 2)}
    seg = [r["seg_p50"] for r in a if num(r.get("seg_p50"))]
    if seg:
        m["seg_p50_mil"] = {"p10": pct(seg, .1), "p50": pct(seg, .5), "p90": pct(seg, .9)}
    avgseg = [r.get("seg_avg") for r in a if num(r.get("seg_avg"))]
    if avgseg:
        m["seg_avg_mil"] = {"p10": pct(avgseg, .1), "p50": pct(avgseg, .5), "p90": pct(avgseg, .9)}
    w = [r["w_p50"] for r in a if num(r.get("w_p50"))]
    if w:
        m["w_p50_mil"] = {"p10": pct(w, .1), "p50": pct(w, .5), "p90": pct(w, .9)}
        m["w_p50_mode"] = Counter([round(x, 1) for x in w]).most_common(6)
    wa = [r["w_p90"] / r["w_p50"] for r in a if num(r.get("w_p90")) and r.get("w_p50")]
    if wa:
        m["w_fanout_ratio(p90/p50)"] = {"p50": round(pct(wa, .5), 2), "p90": round(pct(wa, .9), 2)}
    ang = [r["angle_ok_ratio"] for r in a if num(r.get("angle_ok_ratio"))]
    if ang:
        m["angle_ok_ratio"] = {"p10": pct(ang, .1), "p50": pct(ang, .5), "p90": pct(ang, .9)}
    lens = [r["total_len_mil"] for r in a if num(r.get("total_len_mil"))]
    if lens:
        m["total_len_mil"] = {"p10": pct(lens, .1), "p50": pct(lens, .5), "p90": pct(lens, .9)}
    # 铺铜
    pours = [r for r in a if (r.get("pours") or 0) > 0]
    full = [r for r in pours if (r.get("poured") or 0) >= (r.get("pours") or 0)]
    m["pour_full_ratio"] = round(len(full) / len(a), 3) if a else None
    # 走线分层占比（1 顶层占比）
    topr = []
    for r in a:
        lb = r.get("len_by_layer") or []
        tot = sum(v for _, v in lb) or 1
        d = {str(k): v for k, v in lb}
        if "1" in d:
            topr.append(d["1"] / tot)
    if topr:
        m["top_layer_len_share"] = {"p10": round(pct(topr, .1), 3), "p50": round(pct(topr, .5), 3), "p90": round(pct(topr, .9), 3)}
    return m


G = {k: metrics(v) for k, v in groups.items()}
G["ALL"] = metrics(pcb)

# ---------- 2) 网表实体统计（已导出的） ----------
net_re = re.compile(r"\(\s*\n?(.*?)\n?\)", re.S)
pin_re = re.compile(r"^([A-Za-z0-9_$.\-#+]+)-([0-9]+)$")


def parse_protel(path):
    try:
        t = open(path, encoding="utf-8", errors="replace").read()
    except Exception:
        return None
    # 仅取组件块之后的网络块
    i = t.rfind("]")
    body = t[i + 1:] if i >= 0 else t
    nets = []
    for m in net_re.finditer(body):
        lines = [x.strip() for x in m.group(1).splitlines() if x.strip()]
        if not lines:
            continue
        name = lines[0]
        pins = []
        for ln in lines[1:]:
            tok = ln.split()[0] if ln.split() else ""
            mm = pin_re.match(tok)
            if mm:
                pins.append(mm.group(1) + "." + mm.group(2))
        nets.append((name, pins))
    return nets


net_boards = []
power_prefix = re.compile(r"^(VCC|VDD|VSS|GND|AGND|DGND|VBUS|VBAT|VIN|VOUT|V\+|V\d|\+?\d+V\d?|VBUCK|VCC_|VDD_|PWR|3V3|5V|12V|24V|1V8|2V5)", re.I)
for u, r in idx.items():
    p = ASSETS / u / "netlist_protel2.txt"
    if not p.exists() or p.stat().st_size < 20:
        continue
    nets = parse_protel(p)
    if not nets:
        continue
    pins_all = [pin for _, ps in nets for pin in ps]
    single = sum(1 for _, ps in nets if len(ps) == 1)
    power = sum(1 for nm, _ in nets if power_prefix.match(nm or ""))
    net_boards.append({
        "uuid": u, "name": r.get("name", ""), "copper_layers": r.get("copper_layers"),
        "nets": len(nets), "pins": len(pins_all), "single": single, "power": power,
        "pins_per_net_median": st.median([len(ps) for _, ps in nets]) if nets else 0,
        "max_net_pins": max(len(ps) for _, ps in nets) if nets else 0,
        "largest_net": max(nets, key=lambda x: len(x[1]))[0] if nets else "",
    })

net_stats = {}
if net_boards:
    net_stats = {
        "boards": len(net_boards),
        "nets": {"p10": pct([b["nets"] for b in net_boards], .1), "p50": pct([b["nets"] for b in net_boards], .5), "p90": pct([b["nets"] for b in net_boards], .9)},
        "pins": {"p50": pct([b["pins"] for b in net_boards], .5), "p90": pct([b["pins"] for b in net_boards], .9)},
        "single_pin_net_share": round(st.mean([b["single"] / max(1, b["nets"]) for b in net_boards]), 3),
        "power_net_share": round(st.mean([b["power"] / max(1, b["nets"]) for b in net_boards]), 3),
        "pins_per_net_median": pct([b["pins_per_net_median"] for b in net_boards], .5),
        "max_net_pins_p90": pct([b["max_net_pins"] for b in net_boards], .9),
        "largest_net_top": Counter([b["largest_net"] for b in net_boards]).most_common(8),
    }

# ---------- 3) 阈值建议（给评分器/奖励函数） ----------
thr = {
    "note": "基于 fingerprints_v4 373 块真实成品板（366 块有走线）的分位数；评分器放宽建议取 p10~p90 作为软区间，p5/p95 作为硬边界。",
    "by_layer_group": G,
    "netlist_entities": net_stats,
    "suggested": {
        "angle_ok_ratio_min": 0.9,
        "w_p50_normal_mil": [k for k, _ in (G["ALL"].get("w_p50_mode") or [])[:8]],
        "via_per_track_range": [0.05, 0.6],
        "seg_p50_range_mil": [G["ALL"].get("seg_p50_mil", {}).get("p10"), G["ALL"].get("seg_p50_mil", {}).get("p90")],
        "tracks_per_component_range": [G["ALL"].get("tracks_per_component", {}).get("p10"), G["ALL"].get("tracks_per_component", {}).get("p90")],
        "top_layer_share_range": [G["ALL"].get("top_layer_len_share", {}).get("p10"), G["ALL"].get("top_layer_len_share", {}).get("p90")],
        "pour_full_ratio_ref": G["ALL"].get("pour_full_ratio"),
    },
}
OUT_JSON.write_text(json.dumps(thr, ensure_ascii=False, indent=1), encoding="utf-8")


def fmt(v):
    return "—" if v is None else str(v)


L = []
w = L.append
w("# 布线规则先验 v4（由真实成品板统计得出）")
w("")
w("> 数据：`data/oshwhub/fingerprints_v4.jsonl`（%d 条有效，其中 %d 块有走线）+ 已导出网表实体 %d 块。" % (len(ok), len(pcb), len(net_boards)))
w("> 阈值文件：`reports/wiring_prior_v4.json`（可直接给评分器/奖励函数引用）。")
w("")
w("## 1. 通用线宽（w_p50 的众数）")
w("")
mode = G["ALL"].get("w_p50_mode", [])
w("全量有走线板的线宽中位数众数：**%s**（单位 mil）" % "、".join("%s mil × %d 块" % (k, n) for k, n in mode))
w("")
for g in ["2层", "4层", "6层+"]:
    if g in G:
        mm = G[g].get("w_p50_mil") or {}
        w("- **%s**：线宽 p10 / p50 / p90 = %s / %s / %s mil" % (g, mm.get("p10"), mm.get("p50"), mm.get("p90")))
w("")
w("## 2. 走线几何分位数（按层数）")
w("")
w("| 指标 | 组 | p10 | p50 | p90 |")
w("|---|---|---|---|---|")
keys = [("tracks", "走线数"), ("vias", "过孔数"), ("via_per_track", "过孔/走线"), ("tracks_per_component", "走线/器件"),
        ("tracks_per_pad", "走线/焊盘"), ("seg_p50_mil", "段长中位 mil"), ("seg_avg_mil", "段长均值 mil"),
        ("w_p50_mil", "线宽中位 mil"), ("total_len_mil", "总走线长 mil"), ("angle_ok_ratio", "45°合规率"),
        ("top_layer_len_share", "顶层走线占比")]
for k, nm in keys:
    for g in ["2层", "4层", "6层+", "ALL"]:
        d = G.get(g, {}).get(k)
        if isinstance(d, dict):
            w("| %s | %s | %s | %s | %s |" % (nm, g, fmt(d.get("p10")), fmt(d.get("p50")), fmt(d.get("p90"))))
w("")
w("## 3. 铺铜与线宽扇出")
w("")
for g in ["2层", "4层", "6层+", "ALL"]:
    if g in G:
        w("- **%s**：铺铜全填比例 %s；线宽 p90/p50 之比的 p50 %s" % (
            g, fmt(G[g].get("pour_full_ratio")), fmt((G[g].get("w_fanout_ratio(p90/p50)") or {}).get("p50"))))
w("")
w("## 4. 原理图网表结构（已导出实体 %d 块）" % len(net_boards))
w("")
if net_stats:
    w("| 指标 | 值 |")
    w("|---|---|")
    w("| 每板网络数 p10 / p50 / p90 | %s / %s / %s |" % (net_stats["nets"]["p10"], net_stats["nets"]["p50"], net_stats["nets"]["p90"]))
    w("| 每板引脚总数 p50 / p90 | %s / %s |" % (net_stats["pins"]["p50"], net_stats["pins"]["p90"]))
    w("| 每网络引脚数中位（板级中位） | %s |" % net_stats["pins_per_net_median"])
    w("| 最大网络的引脚数 p90 | %s |" % net_stats["max_net_pins_p90"])
    w("| 单引脚网络占比（平均） | %.1f%% |" % (100 * net_stats["single_pin_net_share"]))
    w("| 疑似电源网占比（VCC/GND/3V3… 前缀） | %.1f%% |" % (100 * net_stats["power_net_share"]))
    w("| 最大网络命名 Top | %s |" % "、".join("%s×%d" % (k, n) for k, n in net_stats["largest_net_top"]))
    w("")
    w("明细：")
    w("")
    w("| 板 | 层 | 网络数 | 引脚数 | 单脚网 | 电源网 | 最大网 |")
    w("|---|---|---|---|---|---|---|")
    for b in sorted(net_boards, key=lambda x: -x["nets"])[:15]:
        w("| %s | %s | %d | %d | %d | %d | %s(%d) |" % (b["name"][:24].replace("|", "/"), b["copper_layers"], b["nets"], b["pins"], b["single"], b["power"], b["largest_net"][:18], b["max_net_pins"]))
else:
    w("（暂无已导出网表实体）")
w("")
w("## 5. 给评分器/奖励函数的建议阈值")
w("")
s = thr["suggested"]
w("| 规则 | 建议 |")
w("|---|---|")
w("| 45° 合规率 | ≥ %.2f（正常值 p10 已达 %.3f 左右） |" % (s["angle_ok_ratio_min"], G["ALL"].get("angle_ok_ratio", {}).get("p10") or 0))
w("| 常用线宽白名单 | %s mil |" % "、".join(str(x) for x in s["w_p50_normal_mil"][:8]))
w("| 过孔/走线比软区间 | %s ~ %s |" % tuple(s["via_per_track_range"]))
w("| 段长中位软区间 | %s ~ %s mil |" % tuple(s["seg_p50_range_mil"]))
w("| 走线/器件软区间 | %s ~ %s |" % tuple(s["tracks_per_component_range"]))
w("| 顶层走线占比软区间 | %s ~ %s |" % tuple(s["top_layer_share_range"]))
w("| 铺铜全填比例参考 | %s |" % s["pour_full_ratio_ref"])
w("")
w("> 说明：这些是「真实工程师成品板长什么样」的经验分布，不是硬性对错；用于评分器的软扣分、奖励 shaping 或异常检测（偏离 p10/p90 越多扣分越重）。")
OUT_MD.write_text("\n".join(L) + "\n", encoding="utf-8")
print("written", OUT_MD, "boards_with_netlist", len(net_boards))
