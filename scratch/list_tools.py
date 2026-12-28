import json
from pathlib import Path

t = json.loads(Path(r"D:\MOD\LCEDA-PILOT\actions\tools.json").read_text(encoding="utf-8"))
print("tools:", len(t))
for x in t:
    sch = x["input_schema"]
    props = sch.get("properties", {})
    req = set(sch.get("required", []))
    parts = []
    for k, v in props.items():
        ty = v.get("type", "any")
        en = v.get("enum")
        tag = f"{k}:{ty}{'*' if k in req else '?'}"
        if en:
            tag += f"[{'|'.join(map(str, en))}]"
        parts.append(tag)
    print(f'{x["name"]:32} {" ,".join(parts)}')
