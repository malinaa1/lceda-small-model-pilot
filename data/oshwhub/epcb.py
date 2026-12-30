"""EDA 客户端自动备份（online-projects-backup/*.zip）离线解析器。

备份包结构（实测）：
  project.json            工程索引
  PCB/<uuid>.epcb         每个 PCB 一个文件，逐行 JSON 数组
  SHEET/<id>/*.esch       原理图分页
  FOOTPRINT/*.efoo, SYMBOL/*.esym, BLOB/*.eblob

.epcb 行格式（实测，首元素即类型）：
  ["LINE", id, ?, net, layer, x0, y0, x1, y1, width, ...]
  ["VIA",  id, ?, net, ?,     x,  y,  pad, hole, ...]
  ["POUR", id, ?, net, layer, clearance, name, ...]
  ["POURED", id, pour_id, ?, filled, <path>, ...]
  ["COMPONENT", id, ?, layer, x, y, angle, {attrs}]
  ["LAYER", idx, name, desc, ...]
  ["PAD_NET", pad_id, ?, net, ...]

产出与 epro.pcb_geometry() 同构的几何字典（mil），可直接喂 fingerprint.py。
"""
import json
import os
import zipfile

COPPER_HINT = ("TOP", "BOTTOM", "INNER")


def _nums(seq, out=None):
    """把嵌套的路径序列里所有数字按顺序摊平。"""
    if out is None:
        out = []
    for it in seq:
        if isinstance(it, (list, tuple)):
            _nums(it, out)
        elif isinstance(it, (int, float)) and not isinstance(it, bool):
            out.append(float(it))
    return out


def _pts_from_path(seq):
    v = _nums(seq)
    return [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]


def load_epcb(path):
    tracks, vias, comps, pours, layer_names = [], [], [], [], {}
    pour_geo = {}      # pour_id -> {net, layer, pts}
    poured_pts = {}    # pour_id -> pts
    bad = 0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                o = json.loads(line)
            except Exception:
                bad += 1
                continue
            if not isinstance(o, list) or not o:
                continue
            k = o[0]
            try:
                if k == "LINE":
                    tracks.append({
                        "net": o[3], "layer": o[4],
                        "x0": float(o[5]), "y0": float(o[6]),
                        "x1": float(o[7]), "y1": float(o[8]),
                        "w": float(o[9]) if len(o) > 9 and o[9] is not None else None,
                    })
                elif k == "VIA":
                    net = o[3] if len(o) > 3 else ""
                    vias.append({
                        "net": net,
                        "x": float(o[5]), "y": float(o[6]),
                        "pad": float(o[7]) if len(o) > 7 and isinstance(o[7], (int, float)) else None,
                        "hole": float(o[8]) if len(o) > 8 and isinstance(o[8], (int, float)) else None,
                    })
                elif k == "COMPONENT":
                    comps.append({
                        "id": o[1],
                        "layer": o[3],
                        "x": float(o[4]), "y": float(o[5]),
                        "angle": o[6] if len(o) > 6 else None,
                    })
                elif k == "LAYER":
                    if len(o) > 2:
                        layer_names[o[1]] = str(o[2])
                elif k == "POUR":
                    net = o[3]
                    layer = o[4]
                    pts = []
                    for it in o[8:]:
                        if isinstance(it, list) and len(it) >= 5 and it[0] == "R":
                            x, y, w, h = it[1], it[2], it[3], it[4]
                            pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
                    pour_geo[o[1]] = {"net": net, "layer": layer, "pts": pts, "poured": False}
                elif k == "POURED":
                    pid = o[2] if len(o) > 2 else None
                    path_seq = None
                    for it in o[5:]:
                        if isinstance(it, list):
                            path_seq = it
                            break
                    if pid is not None and path_seq is not None:
                        poured_pts[pid] = _pts_from_path(path_seq)
            except (IndexError, ValueError, TypeError):
                bad += 1
                continue

    for pid, g in pour_geo.items():
        pp = poured_pts.get(pid)
        if pp:
            g["pts"] = pp
            g["poured"] = True
        pours.append(g)

    copper = sorted(n for i, n in layer_names.items() if any(h in str(n).upper() for h in COPPER_HINT))
    # 名称去重（TOP/BOTTOM/INNER1..），用来判断叠层数
    cu_set = sorted(set(copper))
    return {
        "tracks": tracks,
        "vias": vias,
        "components": comps,
        "pours": pours,
        "poured": sum(1 for p in pours if p.get("poured")),
        "layers": cu_set,
        "copper_layers": len(cu_set),
        "layer_names": {str(k): v for k, v in layer_names.items()},
        "bad_lines": bad,
    }


def _pick_epcb(dirpath):
    """一个备份里可能有多个 PCB（板/原理图/延长板），取几何最丰富的那个。"""
    best, best_n = None, -1
    for root, _dirs, files in os.walk(dirpath):
        if os.path.basename(root) != "PCB":
            continue
        for fn in files:
            if not fn.endswith(".epcb"):
                continue
            p = os.path.join(root, fn)
            n = os.path.getsize(p)
            if n > best_n:
                best, best_n = p, n
    return best


def from_backup(path):
    """path 可以是 zip 或已解包的备份目录；返回 (geometry, pcb_path)。"""
    import tempfile
    tmp = None
    try:
        if os.path.isdir(path):
            d = path
        else:
            tmp = tempfile.mkdtemp(prefix="bk_")
            with zipfile.ZipFile(path) as z:
                z.extractall(tmp)
            d = tmp
        pcb = _pick_epcb(d)
        if not pcb:
            raise ValueError("备份里没有 PCB/*.epcb")
        return load_epcb(pcb), pcb
    finally:
        if tmp:
            pass  # 交给系统临时目录清理，便于排查


if __name__ == "__main__":
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from fingerprint import fingerprint
    for p in sys.argv[1:]:
        g, pcb = from_backup(p)
        rec = fingerprint(g, meta={"source": p, "source_kind": "client_backup", "pcb_file": os.path.basename(pcb)})
        rec["stack"] = {"copper_layers": g["copper_layers"], "layers": g["layers"], "bad_lines": g["bad_lines"]}
        print(json.dumps(rec, ensure_ascii=False, indent=1))
