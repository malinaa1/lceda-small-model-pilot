# -*- coding: utf-8 -*-
"""eval/build_holdout.py —— 锁定留出集（holdout）

规则：
  1) 按「层数 × 品类」分层抽样，保证每档都有代表
  2) 选谁由 uuid 的 sha256 决定，不由人挑（防主观挑选）
  3) 一旦生成 eval/holdout.json 就写锁；之后任何训练集清单都必须排除这些 uuid

用法：
  python eval/build_holdout.py            # 首次生成（有锁则拒绝）
  python eval/build_holdout.py --force    # 重新生成（会作废旧锁，需人工确认）
  python eval/build_holdout.py --check    # 只校验当前语料是否与锁一致
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORPUS = ROOT / "data" / "oshwhub" / "fingerprints_v4.jsonl"
OUT = ROOT / "eval" / "holdout.json"


def h(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def load_corpus():
    recs = []
    if not CORPUS.exists():
        return recs
    with open(CORPUS, encoding="utf-8") as fp:
        for ln in fp:
            ln = ln.strip()
            if not ln:
                continue
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get("ok") and (r.get("tracks") or 0) >= 50:
                recs.append(r)
    return recs


def layer_bucket(n):
    if not isinstance(n, int):
        return "?"
    if n <= 2:
        return "2L"
    if n <= 4:
        return "4L"
    return "6L+"


def pick(recs, n_hold):
    """分层 + 哈希排序选样。"""
    buckets = {}
    for r in recs:
        key = (layer_bucket(r.get("copper_layers")), r.get("cat") or "其他")
        buckets.setdefault(key, []).append(r)
    # 每个桶按 uuid 哈希排序，保证可复现且不参主观意愿
    for k in buckets:
        buckets[k].sort(key=lambda r: h(r["uuid"]))
    layers = sorted(buckets.keys())
    chosen = []
    i = 0
    while len(chosen) < n_hold and any(buckets[k] for k in layers):
        k = layers[i % len(layers)]
        if buckets[k]:
            chosen.append(buckets[k].pop(0))
        i += 1
    return chosen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()

    recs = load_corpus()
    if not recs:
        print("语料为空")
        return 1

    if OUT.exists() and not a.force:
        hold = json.loads(OUT.read_text(encoding="utf-8"))
        ids = [x["uuid"] for x in hold["items"]]
        now = {r["uuid"] for r in recs}
        missing = [u for u in ids if u not in now]
        if a.check:
            print("锁存在：%d 题，锁定于 %s" % (len(ids), hold["created"]))
            print("校验锁值：%s" % ("一致" if h("".join(sorted(ids))) == hold["lock"] else "不一致！"))
            print("语料中缺失：%d 块" % len(missing))
            return 0
        print("已存在 holdout 锁（%d 题，%s）。要重建请加 --force" % (len(ids), hold["created"]))
        return 0

    chosen = pick(recs, a.n)
    items = []
    for r in chosen:
        items.append({
            "uuid": r["uuid"],
            "name": r.get("name", ""),
            "cat": r.get("cat", ""),
            "layers": r.get("copper_layers"),
            "tracks": r.get("tracks"),
            "sch_components": r.get("sch_components"),
            "sha": h(r["uuid"])[:16],
        })
    ids = sorted(x["uuid"] for x in items)
    doc = {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "n": len(items),
        "rule": "分层(层数x品类) + uuid sha256 排序取样；永不进训练",
        "lock": h("".join(ids)),
        "items": items,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("已锁定 %d 题 → %s" % (len(items), OUT))
    for x in items:
        print("  %-30s %-6s %s层 T=%s SCH=%s" % (x["name"][:28], x["cat"], x["layers"], x["tracks"], x["sch_components"]))
    print("锁值:", doc["lock"][:32])
    return 0


if __name__ == "__main__":
    sys.exit(main())
