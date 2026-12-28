"""复盘 baseline 原始输出：区分"模型真不会" vs "解析器过严"。"""
from __future__ import annotations
import json, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
rows = json.loads((ROOT / "runs" / "baseline_base.json").read_text(encoding="utf-8"))["rows"]

FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def loose_parse(text: str):
    """宽松解析：去 think、剥代码围栏、允许单个对象。返回 (list|None, 分类标签)"""
    text = re.sub(r"<think.*?</think\s*>", "", text, flags=re.S).strip()
    if not text:
        return None, "empty"
    cands = [m.group(1) for m in FENCE.finditer(text)]
    if text.startswith("[") or text.startswith("{"):
        cands.append(text)
    blob = re.search(r"\[.*\]", text, re.S)
    if blob:
        cands.append(blob.group(0))
    obj = re.search(r"\{.*\}", text, re.S)
    if obj:
        cands.append(obj.group(0))
    for c in cands:
        c = c.strip()
        try:
            data = json.loads(c)
        except Exception:
            continue
        if isinstance(data, list):
            return data, "array"
        if isinstance(data, dict):
            return [data], "single_object"
    # 有 JSON 字符但解析不了
    if "{" in text or "[" in text:
        return None, "broken_json"
    return None, "prose_only"


stat = Counter()
detail = []
for r in rows:
    acts, kind = loose_parse(r["raw"] or "")
    still_fail = not r["parse_ok"]
    stat[(r["parse_ok"], kind)] += 1
    rescue = acts is not None and still_fail
    detail.append({
        "id": r["id"], "cat": r["category"], "old_parse": r["parse_ok"],
        "kind": kind, "rescued": rescue,
        "n_actions": len(acts) if acts else 0,
        "emitted": r["emitted_actions"],
    })

print("=== 原始 parse 失败原因分布 ===")
for (ok, kind), n in sorted(stat.items(), key=lambda kv: -kv[1]):
    print(f"  old_parse={ok!s:5} kind={kind:14} n={n}")

rescued = [d for d in detail if d["rescued"]]
print(f"\n宽松解析可救回：{len(rescued)} 条 / 36")
for d in rescued:
    print(f"  {d['id']:32} {d['kind']:14} n_actions={d['n_actions']}")

print("\n=== 剩余真·失败（宽松解析也无 JSON）===")
for d in detail:
    if not d["rescued"] and not d["old_parse"]:
        print(f"  {d['id']:32} kind={d['kind']}")

json.dump(detail, (ROOT / "runs" / "baseline_base_rescore.json").open("w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
