import json
raw = open(r"runs\fp_src_raw.txt", encoding="utf-8", errors="replace").read()
i = raw.find('{"len"')
dec = json.JSONDecoder()
obj, end = dec.raw_decode(raw[i:])
src = obj["src"]
print("src len", len(src))
parts = src.split("|\n")
print("parts", len(parts))
kinds = {}
recs = []
for p in parts:
    try:
        d = json.loads(p)
    except Exception:
        continue
    kinds[d.get("type")] = kinds.get(d.get("type"), 0) + 1
    recs.append(d)
print("kinds", kinds)
for d in recs:
    if d.get("type") not in ("LAYER","DOCHEAD"):
        print(json.dumps(d, ensure_ascii=False)[:500])
