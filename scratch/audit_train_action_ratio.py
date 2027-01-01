import json
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
p = ROOT / "data/pcb_mix_4b_v3/train.jsonl"
tt = Counter()
tools = Counter()
roles = Counter()
assistant_json_kind = Counter()
n = 0
samples = {}
for line in p.open(encoding="utf-8"):
    r = json.loads(line)
    n += 1
    t = r.get("task_type") or r.get("_src") or "?"
    tt[t] += 1
    msgs = r.get("messages", [])
    for m in msgs:
        roles[m.get("role")] += 1
    for m in msgs:
        if m.get("role") == "assistant":
            c = (m.get("content") or "").strip()
            if c.startswith("{"):
                try:
                    d = json.loads(c)
                    if isinstance(d, dict):
                        if "tool" in d:
                            tools["tool:" + str(d["tool"])] += 1
                        if "actions" in d and isinstance(d["actions"], list):
                            for a in d["actions"]:
                                if isinstance(a, dict) and "tool" in a:
                                    tools["actions:" + str(a["tool"])] += 1
                        keys = tuple(sorted(d.keys()))
                        assistant_json_kind[keys] += 1
                except Exception:
                    assistant_json_kind["bad_json"] += 1
    if t not in samples:
        samples[t] = True

print("total", n)
print("task_type:", tt.most_common(30))
print("roles:", roles.most_common())
print("tools top:", tools.most_common(25))
print("assistant json keys top:", assistant_json_kind.most_common(15))
