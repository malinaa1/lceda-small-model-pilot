# -*- coding: utf-8 -*-
"""eval/scorer.py —— 统一的 PCB 设计评分器

对标学界口径（SCHetch / SchGen）：
  1) Pass Rate        —— 零关键错误率（我们映射为 DRC=0）
  2) Netlist Accuracy —— Jaccard = T/(A+B-T)，配 Precision / Recall
  3) Spatial Violation—— 器件/导线包围盒重叠量（越低越好）
  4) Engineering Score—— 本项目自有：布线指纹与「人类工程师分布」的贴合度（0-100）

用法：
  python eval/scorer.py corpus                     # 打印语料分布基线（供对照）
  python eval/scorer.py score <uuid 或 "全部">      # 给板子打分并排序
  python eval/scorer.py netlist pred.json ref.json  # 网表 Jaccard / P / R
"""
import json
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data" / "oshwhub" / "fingerprints_v4.jsonl"

FEATURES = ("angle_ok_ratio", "seg_p50", "seg_avg", "w_p10", "w_p50", "w_p90",
            "via_per_1000mil", "layer_inner_share", "pour_fill_rate", "comp_per_1000mil")


def _num(x):
    try:
        if x is None or x == "":
            return None
        return float(x)
    except Exception:
        return None


def derive(rec):
    """把一条原始记录换算成可比的特征字典。"""
    f = {}
    f["angle_ok_ratio"] = _num(rec.get("angle_ok_ratio"))
    f["seg_p50"] = _num(rec.get("seg_p50"))
    f["seg_avg"] = _num(rec.get("seg_avg"))
    f["w_p10"] = _num(rec.get("w_p10"))
    f["w_p50"] = _num(rec.get("w_p50"))
    f["w_p90"] = _num(rec.get("w_p90"))

    total = _num(rec.get("total_len_mil")) or 0.0
    per_k = (1000.0 / total) if total > 0 else 0.0
    vias = _num(rec.get("vias"))
    f["via_per_1000mil"] = (vias * per_k) if vias else None
    comps = _num(rec.get("components"))
    f["comp_per_1000mil"] = (comps * per_k) if comps else None

    pours = _num(rec.get("pours")) or 0.0
    poured = _num(rec.get("poured")) or 0.0
    f["pour_fill_rate"] = (poured / pours) if pours > 0 else None

    # 内层走线占比：内层 layer id 通常不在 {1(Top),2(Bottom)} 里
    by = rec.get("len_by_layer") or []
    tot = sum(v for _, v in by) or 0.0
    inner = sum(v for k, v in by if str(k) not in ("1", "2"))
    f["layer_inner_share"] = (inner / tot) if tot > 0 else None

    f["layers"] = _num(rec.get("copper_layers"))
    f["comps"] = comps
    f["sch_comps"] = _num(rec.get("sch_components"))
    f["tracks"] = _num(rec.get("tracks"))
    return f


def load(path=CORPUS):
    recs = []
    if not Path(path).exists():
        return recs
    with open(path, encoding="utf-8") as fp:
        for ln in fp:
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get("ok") and (r.get("tracks") or 0) > 0:
                recs.append(r)
    return recs


def corpus_stats(recs):
    """每个特征的稳健分布（中位数 + IQR），作为「工程师常态」的锚。"""
    out = {}
    for k in FEATURES:
        vals = [derive(r)[k] for r in recs]
        vals = [v for v in vals if v is not None]
        if len(vals) < 3:
            continue
        vals.sort()
        q1 = vals[int(len(vals) * 0.25)]
        q3 = vals[int(len(vals) * 0.75)]
        out[k] = {"n": len(vals), "median": st.median(vals), "q1": q1, "q3": q3,
                  "min": vals[0], "max": vals[-1]}
    return out


def _band_score(v, s):
    """落在 IQR 内得满分，越界按 IQR 宽度线性衰减。"""
    if v is None or s is None:
        return None
    med, q1, q3 = s["median"], s["q1"], s["q3"]
    width = max(q3 - q1, 1e-6)
    if q1 <= v <= q3:
        return 1.0
    d = (q1 - v) if v < q1 else (v - q3)
    return max(0.0, 1.0 - d / (3 * width))


WEIGHTS = {  # 合计 100
    "angle_ok_ratio": 25,
    "pour_fill_rate": 15,
    "via_per_1000mil": 12,
    "seg_p50": 12,
    "w_p50": 12,
    "w_p90": 8,
    "layer_inner_share": 8,
    "comp_per_1000mil": 8,
}


def engineering_score(rec, stats):
    f = derive(rec)
    total_w, acc = 0.0, 0.0
    detail = {}
    for k, w in WEIGHTS.items():
        s = stats.get(k)
        sc = 1.0 if k == "angle_ok_ratio" and f[k] is not None else _band_score(f[k], s)
        if k == "angle_ok_ratio" and f[k] is not None:
            sc = max(0.0, min(1.0, (f[k] - 0.90) / 0.10))  # 90% 以下开始扣分
        if sc is None:
            continue
        detail[k] = round(sc, 3)
        acc += sc * w
        total_w += w
    score = (acc / total_w * 100) if total_w else 0.0
    return round(score, 1), detail


# ---------------- 网表对比（Jaccard / P / R） ----------------

def _norm_netlist(obj):
    """支持两种形态：{nets:{name:[terminals]}} 或 [{'name':..,'nodes':[..]}]"""
    nets = {}
    if isinstance(obj, dict) and "nets" in obj:
        raw = obj["nets"]
    elif isinstance(obj, list):
        raw = obj
    elif isinstance(obj, dict) and "components" in obj:
        # 只有元件表：退化为「元件->引脚集合」不可比，返回空
        return {}
    else:
        raw = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            term = v if isinstance(v, list) else (v.get("nodes") if isinstance(v, dict) else [])
            nets[str(k)] = frozenset(map(str, term))
    else:
        for n in raw:
            term = (n.get("nodes") or n.get("pins") or []) if isinstance(n, dict) else []
            nm = str(n.get("name") or n.get("netName") or "") if isinstance(n, dict) else ""
            if nm:
                nets[nm] = frozenset(map(str, term))
    return nets


def netlist_metrics(pred, ref):
    P, R = _norm_netlist(pred), _norm_netlist(ref)
    if not P or not R:
        return {"error": "empty netlist", "A": len(R), "B": len(P)}
    matched = 0
    for nm, term in P.items():
        if nm in R and R[nm] == term:
            matched += 1
    A, B, T = len(R), len(P), matched
    return {
        "A_ref_nets": A, "B_pred_nets": B, "T_matched": T,
        "jaccard": round(T / (A + B - T), 4) if (A + B - T) else 0.0,
        "precision": round(T / B, 4) if B else 0.0,
        "recall": round(T / A, 4) if A else 0.0,
    }


# ---------------- 空间违规（包围盒重叠） ----------------

def _boxes(items):
    out = []
    for it in items or []:
        b = it.get("bbox") if isinstance(it, dict) else None
        if isinstance(b, list) and len(b) == 4:
            out.append(tuple(map(float, b)))
    return out


def spatial_violation(boxes):
    """两两包围盒重叠面积之和 / 总面积，0 表示完全无重叠。"""
    if len(boxes) < 2:
        return 0.0
    inter = 0.0
    for i in range(len(boxes)):
        x1, y1, x2, y2 = boxes[i]
        for j in range(i + 1, len(boxes)):
            a1, b1, a2, b2 = boxes[j]
            w = min(x2, a2) - max(x1, a1)
            h = min(y2, b2) - max(y1, b1)
            if w > 0 and h > 0:
                inter += w * h
    area = sum(abs(b[2] - b[0]) * abs(b[3] - b[1]) for b in boxes)
    return round(inter / area, 4) if area else 0.0


# ---------------- CLI ----------------

def main(argv):
    mode = argv[1] if len(argv) > 1 else "corpus"
    recs = load()
    if not recs:
        print("语料为空：先跑批任务生成 data/oshwhub/fingerprints_v4.jsonl")
        return
    stats = corpus_stats(recs)

    if mode == "corpus":
        print("语料 %d 块，特征分布（中位数 / Q1-Q3）：\n" % len(recs))
        print("%-20s %8s %10s %10s %8s" % ("特征", "中位数", "Q1", "Q3", "样本"))
        for k, s in stats.items():
            print("%-20s %8.2f %10.2f %10.2f %8d" % (k, s["median"], s["q1"], s["q3"], s["n"]))
        layers = {}
        for r in recs:
            L = r.get("copper_layers")
            if isinstance(L, int):
                layers[L] = layers.get(L, 0) + 1
        print("\n层数分布:", dict(sorted(layers.items())))
        scs = [engineering_score(r, stats)[0] for r in recs]
        print("全语料工程分：中位 %.1f，最低 %.1f，最高 %.1f" % (st.median(scs), min(scs), max(scs)))
        return

    if mode == "score":
        key = argv[2] if len(argv) > 2 else "全部"
        rows = recs if key == "全部" else [r for r in recs if key in (r.get("name") or "") or key == r.get("uuid")]
        if not rows:
            print("没找到匹配的板")
            return
        out = []
        for r in rows:
            s, d = engineering_score(r, stats)
            out.append((s, r.get("name", "")[:28], r.get("copper_layers"), r.get("sch_components"), d))
        out.sort(reverse=True)
        print("%-32s %6s %4s %6s %s" % ("工程", "分数", "层", "SCH元件", "短板"))
        for s, name, lay, sch, d in out[:20]:
            weak = sorted(d.items(), key=lambda kv: kv[1])[:2]
            print("%-32s %6.1f %4s %6s %s" % (name, s, lay, sch, ",".join("%s=%.2f" % kv for kv in weak)))
        return

    if mode == "netlist":
        pred = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
        ref = json.loads(Path(argv[3]).read_text(encoding="utf-8"))
        print(json.dumps(netlist_metrics(pred, ref), ensure_ascii=False, indent=2))
        return

    print(__doc__)


if __name__ == "__main__":
    main(sys.argv)
