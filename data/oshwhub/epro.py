"""嘉立创EDA专业版 .epro2 工程解析器（离线，不依赖EDA客户端）。

包结构：
  xxxx.epro2 (zip)
    project2.json          工程索引（文档列表/板名）
    工程名.epru            文档流（JSONL 风格，一条元素 = 头对象 + "||" + 载荷对象）

.epru 行格式：  {...头...}||{...载荷...}|
  头对象含 type/id；载荷对象是几何数据（无 type 字段）。
  DOCHEAD 另起一个文档，紧随的载荷对象里带 docType。

坐标单位实测为 mil（100mm 板 ≈ 3937；8mil 线宽=8；过孔 12/24）。
"""
import json
import os
import zipfile
from collections import Counter, defaultdict


def _iter_objs(line):
    for part in line.split("||"):
        part = part.strip().strip("|").strip()
        if not part:
            continue
        try:
            yield json.loads(part)
        except Exception:
            continue


def load_epru(path):
    """把 .epru 解析成 [{meta:{docType...}, elements:[{type,id,p}]}]"""
    docs, cur = [], None
    with open(path, encoding="utf-8") as f:
        for line in f:
            for obj in _iter_objs(line):
                if obj.get("type") == "DOCHEAD":
                    cur = {"meta": None, "elements": []}
                    docs.append(cur)
                    continue
                if cur is None:
                    continue
                if "docType" in obj and cur["meta"] is None:
                    cur["meta"] = obj
                    continue
                if "type" in obj:
                    cur["elements"].append({"type": obj.get("type"), "id": obj.get("id"), "p": None})
                elif cur["elements"] and cur["elements"][-1]["p"] is None:
                    cur["elements"][-1]["p"] = obj
    return docs


def open_epro2(path, workdir=None):
    """解 zip，返回 (project2 dict, epru 路径)"""
    workdir = workdir or (os.path.splitext(path)[0] + "_x")
    os.makedirs(workdir, exist_ok=True)
    if not zipfile.is_zipfile(path):
        raise ValueError(f"不是 zip: {path}")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        z.extractall(workdir)
    proj = {}
    for n in names:
        if n.lower().endswith("project2.json"):
            with open(os.path.join(workdir, n), encoding="utf-8") as f:
                proj = json.load(f)
    epru = [os.path.join(workdir, n) for n in names if n.lower().endswith(".epru")]
    if not epru:
        raise ValueError("包内没有 .epru")
    return proj, epru[0]


def pcb_docs(docs):
    return [d for d in docs if d["meta"] and d["meta"].get("docType") == "PCB"]


def sch_docs(docs):
    return [d for d in docs if d["meta"] and d["meta"].get("docType") == "SCH_PAGE"]


def by_type(doc, *types):
    types = set(types)
    return [e for e in doc["elements"] if e["type"] in types and e["p"]]


def board_outline(doc):
    """返回板框多边形点集（mil）与 bbox"""
    for e in doc["elements"]:
        if e["type"] == "POLY" and e["p"] and e["p"].get("polyType") == "BOARD_OUTLINE":
            return e["p"].get("path")
    return None


def _pts_from_path(path):
    """从 path 里尽量抠出 (x,y) 点。path 结构混杂：['R',..]/[[x,y,'L',x,y,...]]/['CIRCLE',x,y,r]"""
    pts = []
    if not path:
        return pts
    if isinstance(path, list) and path and isinstance(path[0], list):
        seg = path[0]
        nums = [v for v in seg if isinstance(v, (int, float))]
        for i in range(0, len(nums) - 1, 2):
            pts.append((nums[i], nums[i + 1]))
    elif isinstance(path, list):
        tag = path[0] if path and isinstance(path[0], str) else None
        nums = [v for v in path if isinstance(v, (int, float))]
        if tag == "CIRCLE" and len(nums) >= 3:
            x, y, r = nums[0], nums[1], nums[2]
            pts += [(x - r, y - r), (x + r, y + r)]
        else:
            for i in range(0, len(nums) - 1, 2):
                pts.append((nums[i], nums[i + 1]))
    return pts


def bbox_of(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys)) if pts else None


def pcb_geometry(doc):
    """抽出训练/统计算需要的几何集合（均为 mil）"""
    g = {
        "tracks": [],   # dict(net,layer,x0,y0,x1,y1,w)
        "vias": [],     # dict(net,x,y,hole,dia)
        "pours": [],    # dict(net,layer,name,order,pts)
        "poured": 0,
        "components": [],  # dict(layer,x,y,angle,uid)
        "regions": [],  # 禁止区/挖槽
        "nets": [],
    }
    for e in doc["elements"]:
        t, p = e["type"], e["p"]
        if not p:
            continue
        if t == "LINE":
            g["tracks"].append({
                "net": p.get("netName") or "", "layer": p.get("layerId"),
                "x0": p.get("startX"), "y0": p.get("startY"),
                "x1": p.get("endX"), "y1": p.get("endY"), "w": p.get("width"),
            })
        elif t == "VIA":
            g["vias"].append({
                "net": p.get("netName") or "", "x": p.get("centerX"), "y": p.get("centerY"),
                "hole": p.get("holeDiameter"), "dia": p.get("viaDiameter"),
            })
        elif t == "POUR":
            g["pours"].append({
                "net": p.get("netName") or "", "layer": p.get("layerId"),
                "name": p.get("name"), "order": p.get("order"),
                "pts": _pts_from_path(p.get("path")),
            })
        elif t == "POURED":
            g["poured"] += 1
        elif t == "COMPONENT":
            g["components"].append({
                "layer": p.get("layerId"), "x": p.get("x"), "y": p.get("y"),
                "angle": p.get("angle"), "uid": (p.get("attrs") or {}).get("Unique ID"),
            })
        elif t == "REGION":
            g["regions"].append({"layer": p.get("layerId"), "type": p.get("regionType"),
                                 "pts": _pts_from_path(p.get("path"))})
        elif t == "NET":
            g["nets"].append(p.get("netName") or "")
    return g


if __name__ == "__main__":
    import sys
    src = sys.argv[1]
    proj, epru = open_epro2(src)
    docs = load_epru(epru)
    pcb = pcb_docs(docs)
    print("docTypes:", dict(Counter(d["meta"].get("docType") for d in docs if d["meta"])))
    print("pcb docs:", len(pcb))
    d = pcb[0]
    print("pcb elements:", len(d["elements"]), "meta:", {k: d["meta"].get(k) for k in ("uuid", "title", "name")})
    g = pcb_geometry(d)
    print("tracks", len(g["tracks"]), "vias", len(g["vias"]), "pours", len(g["pours"]),
          "poured", g["poured"], "components", len(g["components"]), "regions", len(g["regions"]))
    print("outline:", board_outline(d))
