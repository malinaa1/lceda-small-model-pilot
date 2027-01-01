# -*- coding: utf-8 -*-
import glob, json, zipfile
from pathlib import Path
from collections import Counter

ROOT = Path(r"D:\MOD\LCEDA-PILOT")

def parse_epro(p):
    with zipfile.ZipFile(p) as zf:
        pj = json.loads(zf.read("project2.json").decode("utf-8", errors="ignore"))
        docs = []
        for name in zf.namelist():
            if not name.lower().endswith(".epru"):
                continue
            raw = zf.read(name).decode("utf-8", errors="ignore")
            cur_type = None
            for line in raw.splitlines():
                # 快速预筛，避免对 7 万行无效 JSON parse
                if '"docType"' in line:
                    try:
                        pay = line.split("||", 1)[1].rstrip("|")
                        cur_type = json.loads(pay).get("docType")
                    except Exception:
                        pass
                    continue
                if cur_type != "PCB":
                    continue
                if '"type":"LAYER"' in line or '"type":"TRACK"' in line or '"type":"VIA"' in line or '"type":"PAD"' in line or '"type":"COPPER' in line or '"type":"COMPONENT"' in line:
                    parts = line.split("||")
                    try:
                        h = json.loads(parts[0])
                    except Exception:
                        continue
                    t = h.get("type")
                    pay = {}
                    if len(parts) > 1:
                        try:
                            pay = json.loads(parts[1].strip().strip("|"))
                        except Exception:
                            pass
                    docs.append((t, pay))

    layers = {}
    cnt = Counter()
    copper_pours = 0
    tracks = 0
    vias = 0
    pads = 0
    for t, pay in docs:
        if t == "LAYER":
            lid = pay.get("layerId") or pay.get("id") or pay.get("layer")
            # id 在头里没带进来时按 layerName 合并同层多次定义（use 取并集以 PCB 后出现的定义为准）
            key = (pay.get("layerType"), pay.get("layerName"))
            layers[key] = pay.get("use", True)
        elif t in ("TRACK", "LINE"):
            cnt[t] += 1
            if pay.get("layerId") in (1, 2) or pay.get("layer") in (1, 2):
                tracks += 1
        elif t == "ARC":
            cnt[t] += 1
            tracks += 1
        elif t == "VIA":
            vias += 1
        elif t == "PAD":
            pads += 1
        elif "COPPER" in str(t):
            copper_pours += 1
    # 统计真实启用的信号/电源铜层：TOP + BOTTOM + use=True 的 SIGNAL/PLANE/INTERNAL
    active_cu = [k for k, u in layers.items() if u and (k[0] in ("TOP", "BOTTOM") or str(k[0]).startswith(("SIGNAL", "INNER", "PLANE", "POWER", "GND", "INTERNAL")))]
    # 按信号层名 InnerN 最大值辅助核对
    inners = []
    for (lt, lname), u in layers.items():
        if u and isinstance(lname, str) and lname.startswith("Inner") and lname[5:].isdigit():
            inners.append(int(lname[5:]))
    copper_layers = 2 + max(inners) if inners else (2 if len(active_cu) == 2 else max(2, len(active_cu)))
    return {
        "uuid": pj.get("uuid"), "name": pj.get("title"), "source": "local_epro2",
        "ok": tracks > 0, "copper_layers": copper_layers,
        "layers_detail": sorted([f"{k[0]}:{k[1]}" for k in active_cu]),
        "tracks": tracks, "vias": vias, "pads": pads, "copper_pours": copper_pours,
        "docType_seen": True,
    }

out = ROOT / "data/oshwhub/fingerprints_local_epro2.jsonl"
old_bad = ROOT / "data/oshwhub/fingerprints_local_epro.jsonl"
recs = []
for p in sorted(glob.glob(str(ROOT / "data/oshwhub/*.epro2"))):
    r = parse_epro(p)
    recs.append(r)
    print(f"{r['name'][:26]:28s} copper_layers={r['copper_layers']} tracks={r['tracks']} vias={r['vias']} pads={r['pads']} pours={r['copper_pours']} inner={r['layers_detail']}")

with out.open("w", encoding="utf-8") as f:
    for r in recs:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
if old_bad.exists():
    old_bad.unlink()
print("clean saved ->", out.name)
