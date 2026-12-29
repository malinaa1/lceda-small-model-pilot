"""解析 .epru 工程包（JSON 流，记录连写无分隔），列出文档头与图页 id。

用途：CLI 的 openDocument 需要工程内真实的图页 uuid，
而旧 workspace.json 里记的 uuid 对派生副本无效，必须从工程包本体读。
"""

import json

PATH = r"D:\MOD\LCEDA-PILOT\runs\projects\lceda_ai_test.eprj3\LCEDA-AI-TEST-PCB.epru"

raw = open(PATH, encoding="utf-8").read()
dec = json.JSONDecoder()
i = 0
objs = []
while i < len(raw):
    while i < len(raw) and raw[i] in " \r\n\t":
        i += 1
    if i >= len(raw):
        break
    try:
        obj, end = dec.raw_decode(raw, i)
    except json.JSONDecodeError:
        break
    objs.append(obj)
    i = end

print("对象数:", len(objs))
kinds = {}
for o in objs:
    t = o.get("type") or o.get("docType") or "?"
    kinds[t] = kinds.get(t, 0) + 1
print("类型分布:", kinds)

print("\n--- DOCHEAD / 含 uuid 的头部 ---")
for o in objs:
    s = json.dumps(o, ensure_ascii=False)
    if "DOCHEAD" in s or "uuid" in s.lower():
        keys = {k: o[k] for k in o if k.lower() in {"type", "uuid", "id", "title", "name", "doctype", "docid"}}
        if keys:
            print(json.dumps(keys, ensure_ascii=False)[:300])
