# -*- coding: utf-8 -*-
"""线1：离线解析本地 .epro2 拿真实层数与层叠，并构建多层板优先的混合采集队列。"""
import glob, json, re, zipfile
from pathlib import Path
from collections import Counter

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OUT = ROOT / "data/oshwhub/fingerprints_local_epro.jsonl"

# 查看 epru 里板层信息存在哪种图元里（layer / stackup / LAYER）
def inspect_epru_layers(zf):
    names = zf.namelist()
    eprus = [n for n in names if n.lower().endswith(".epru")]
    layer_defs = []
    pcb_stats = []
    for n in eprus:
        raw = zf.read(n).decode("utf-8", errors="ignore")
        doc_type = None
        lcount = Counter()
        cur_layers = {}
        has_pcb = False
        for line in raw.splitlines():
            for part in line.split("||"):
                part = part.strip().strip("|").strip()
                if not part.startswith("{") and not part.startswith("["):
                    continue
                try:
                    o = json.loads(part)
                except Exception:
                    continue
                if not isinstance(o, dict):
                    continue
                if o.get("type") == "DOCHEAD":
                    has_pcb = False
                    continue
                if "docType" in o:
                    doc_type = o.get("docType")
                    has_pcb = str(doc_type) in ("PCB", "3", "pcb") or "PCB" in str(doc_type).upper()
                    continue
                t = str(o.get("type", "")).upper()
                lcount[t] += 1
                # 探测铜层配置字段
                if t in ("LAYER", "LAYERS", "STACKUP", "LAYERSTACK") or "LAYER" in t and len(layer_defs) < 60:
                    layer_defs.append({"file": n, "t": o.get("type"), "o": o})
        if has_pcb or lcount.get("TRACK") or lcount.get("PAD") or lcount.get("VIA") or lcount.get("COPPERAREA"):
            pcb_stats.append({
                "file": n, "docType": doc_type,
                "TRACK": lcount.get("TRACK", 0), "VIA": lcount.get("VIA", 0),
                "PAD": lcount.get("PAD", 0), "COPPERAREA": lcount.get("COPPERAREA", 0),
                "types_top": lcount.most_common(12),
            })
    return layer_defs, pcb_stats

results = []
for p in sorted(glob.glob(str(ROOT / "data/oshwhub/*.epro2"))):
    try:
        with zipfile.ZipFile(p) as zf:
            proj_json = json.loads(zf.read("project2.json").decode("utf-8", errors="ignore")) if "project2.json" in zf.namelist() else {}
            ldefs, pstats = inspect_epru_layers(zf)
        # 提取信号铜层编号（通常 layer id 1=Top, 2=Bottom, 3/4...内层）
        copper_ids = set()
        for ld in ldefs:
            o = ld.get("o", {})
            lid = o.get("id") or o.get("layerId") or o.get("layer")
            name = str(o.get("name") or o.get("title") or "")
            # 层叠对象若带 layer 列表另算
            for k in ("layers", "layerList"):
                if isinstance(o.get(k), list):
                    for x in o[k]:
                        if isinstance(x, dict):
                            nid = x.get("id") or x.get("layerId")
                            if nid is not None and ("signal" in str(x.get("type", "")).lower() or "signal" in str(x.get("name", "")).lower() or int(nid) in (1,2,3,4,5,6,7,8,9,10) and x.get("inStackup") is not False):
                                copper_ids.add(nid)
            if lid is not None and isinstance(lid, (int, str)) and str(lid).isdigit():
                lid_i = int(lid)
                if lid_i in range(1, 41) and ("inner" in name.lower() or "top" in name.lower() or "bottom" in name.lower() or "signal" in str(o.get("type","")).lower() or "signal" in str(o.get("key","")).lower() or ld.get("t")=="LAYER"):
                    copper_ids.add(lid_i)
        rec = {
            "file": Path(p).name, "source": "local_epro2",
            "name": Path(p).name.replace("ProPrj_", "").split("_2026")[0],
            "pcb_docs": len(pstats), "pcb_stats": pstats,
            "max_signal_layer_id": max(copper_ids) if copper_ids else None,
            "copper_layer_guess": max(copper_ids) if copper_ids else None,
            "layer_def_sample": ldefs[:2],
        }
        results.append(rec)
        print(f"{rec['name'][:28]:30s} pcb_docs={len(pstats)} layers_guess={rec['copper_layer_guess']} "
              f"stats={[(s['TRACK'], s['VIA']) for s in pstats]}")
    except Exception as e:
        print("ERR", Path(p).name, e)

# 落盘前把过长的 sample 精简
for r in results:
    r["layer_def_sample"] = r["layer_def_sample"][:2]

with OUT.open("w", encoding="utf-8") as f:
    for r in results:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
print("saved local epro2 analysis ->", OUT.name)

# 构建多层板优先的待剖队列（合并 relogin 剩余 + night_pro_queue 未跑 378 块）
seen_uuids = set()
ok_uuids = set()
for gp in glob.glob(str(ROOT / "data/oshwhub/fingerprints*.jsonl")):
    for line in Path(gp).open(encoding="utf-8"):
        try:
            o = json.loads(line)
            u = o.get("uuid")
            if u:
                seen_uuids.add(u)
                if o.get("ok"):
                    ok_uuids.add(u)
        except Exception:
            pass

pro_q = json.loads((ROOT / "data/oshwhub/night_pro_queue.json").read_text(encoding="utf-8"))
pro_untried = []
seen_p = set()
for it in pro_q:
    u = it.get("uuid")
    if u and u not in seen_p and u not in seen_uuids:
        seen_p.add(u)
        pro_untried.append({"uuid": u, "name": it.get("name") or "", "kind": "pro_untried"})

# 已经在 relogin 跑过的未成功项也保留在队尾（relogin worker 读 overnight_failed_queue）
# 这里只把高多层概率的 pro_untried 写成一个优先队列，由 relogin worker 合并读取
kw_hi = re.compile(r"主板|泰山|庐山|黄山|RK35|RK|K230|四层|4层|六层|6层|八层|8层|10层|十层|多层|工控|核心板|FPGA|服务器|显卡|开发板|鸿蒙|树莓派|香橙派|展锐|全志|瑞芯微|算力|AI", re.I)
hi_pro = [x for x in pro_untried if kw_hi.search(x["name"])]
lo_pro = [x for x in pro_untried if not kw_hi.search(x["name"])]
print(f"pro_untried total={len(pro_untried)}, hi-priority multilayer/devboard candidates={len(hi_pro)}")

out_q = hi_pro + lo_pro
(ROOT / "data/oshwhub/priority_pro_untried_queue.json").write_text(json.dumps(out_q, ensure_ascii=False, indent=2), encoding="utf-8")
print("hi candidates sample:", [x["name"][:22] for x in hi_pro[:25]])
