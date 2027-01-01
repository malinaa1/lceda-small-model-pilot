import json
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
p = ROOT / "data/oshwhub/sft_v4.jsonl"
n = 0
kinds = Counter()
with_tool = 0
toolnames = Counter()
first = None
for line in p.open(encoding="utf-8"):
    n += 1
    if first is None:
        first = line[:1500]
    try:
        r = json.loads(line)
    except Exception:
        kinds["bad"] += 1
        continue
    kinds[r.get("task_type", r.get("kind", "?"))] += 1
    has_tool = False
    for m in r.get("messages", []):
        if m.get("role") == "tool":
            has_tool = True
        if m.get("role") == "assistant":
            c = (m.get("content") or "")
            if '"actions"' in c or '"tool"' in c:
                try:
                    d = json.loads(c.strip().removeprefix("FINAL:").strip())
                    if isinstance(d, dict):
                        if "tool" in d:
                            toolnames[d["tool"]] += 1
                        for a in d.get("actions", []) or []:
                            if isinstance(a, dict) and "tool" in a:
                                toolnames[a["tool"]] += 1
                except Exception:
                    pass
    with_tool += int(has_tool)
print("n=", n, "with_tool_role=", with_tool)
print("kinds:", kinds.most_common(15))
print("toolnames:", toolnames.most_common(20))
print("first:", first)
