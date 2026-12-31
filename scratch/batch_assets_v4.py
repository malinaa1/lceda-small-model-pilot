# -*- coding: utf-8 -*-
"""v4 资产补齐批处理：给 fingerprints_v4 中 ok 的板子导出 铜层截图 PNG + 网表实体（JLCEDA JSON + Protel2 文本）
输出：data/oshwhub/assets/<uuid>/...；索引 data/oshwhub/assets_index.jsonl；进度页 reports/progress_assets_v4.html
用法：python scratch/batch_assets_v4.py [--min-layers 4] [--limit N]
"""
import json, os, subprocess, sys, time
from collections import Counter
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
SRC = ROOT / "data/oshwhub/fingerprints_v4.jsonl"
ASSETS = ROOT / "data/oshwhub/assets"
INDEX = ROOT / "data/oshwhub/assets_index.jsonl"
PAGE = ROOT / "reports/progress_assets_v4.html"
OPEN = ROOT / "actions/scripts/open_project.js"
EXPORT = ROOT / "scratch/export_assets.js"
PROBE = ROOT / "scratch/probe_user.js"
PROTECT_SID = os.environ.get("LCEDA_PROTECT_SID", "e5d77ea3-5b96-47a3-99b1-09d025a2ea26")
SID = os.environ.get("LCEDA_SID", "")
RESTART_EVERY = 5
RESTART_AFTER_SEC = 300
T_START = time.time()


def new_session():
    global SID
    old = SID
    try:
        if old and old != PROTECT_SID:
            subprocess.run([EXE, "session", "close", "--session", old], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=20000)
    except Exception:
        pass
    p = subprocess.run([EXE, "open", "--headless", "true"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{") and "sessionId" in line:
            try:
                SID = json.loads(line)["value"]["sessionId"]
                return SID
            except Exception:
                pass
    return None


def cli(js, args=None, timeout=180000):
    cmd = [EXE, "invoke", "--session", SID, "--code-file", str(js), "--timeout", str(timeout)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout / 1000 + 40)
    except Exception as e:
        return {"ok": False, "error": "TMO:" + str(e)[:100]}
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{") and '"ok"' in line:
            try:
                return json.loads(line)
            except Exception:
                pass
    return {"ok": False, "error": ((p.stdout or "") + (p.stderr or ""))[-160:]}


def warm():
    try:
        cli(PROBE, timeout=30000)
        time.sleep(3)
    except Exception:
        pass


def export_one(uuid, name, rec):
    t0 = time.time()
    out = ASSETS / uuid
    out.mkdir(parents=True, exist_ok=True)
    r1 = cli(OPEN, {"project_uuid": uuid}, 150000)
    if not r1.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "open", "err": str(r1.get("error") or r1.get("value"))[:140],
                "sec": round(time.time() - t0, 1)}
    r2 = cli(EXPORT, {"out_dir": str(out).replace("\\", "/"), "uuid": uuid}, 420000)
    if not r2.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "export", "err": str(r2.get("error"))[:140],
                "sec": round(time.time() - t0, 1)}
    v = r2.get("value") or {}
    layers = []
    for l in (v.get("layers") or []):
        fn = os.path.basename(l.get("path") or "")
        fp = out / fn
        if fn and fp.exists() and fp.stat().st_size > 0:
            layers.append({"id": l.get("id"), "name": l.get("name"), "file": fn, "bytes": fp.stat().st_size})
    net = v.get("net") or {}
    files_ok = (out / "netlist_jlceda.json").exists() and (out / "netlist_jlceda.json").stat().st_size > 0
    rec2 = {"uuid": uuid, "name": name, "ok": bool(layers) or files_ok, "stage": "assets",
            "sec": round(time.time() - t0, 1), "copper_layers": rec.get("copper_layers"),
            "layers": layers, "net": {"comps": net.get("comps"), "bytes": net.get("bytes"),
                                       "protel_bytes": net.get("protel_bytes")},
            "protel": (out / "netlist_protel2.txt").exists(), "errs": (v.get("errs") or [])[:5]}
    if not rec2["ok"]:
        rec2["stage"] = "empty"
        rec2["err"] = str(v.get("errs"))[:120]
    return rec2


HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta http-equiv="refresh" content="20">
<title>LCEDA-PILOT 资产补齐进度</title><style>body{margin:0;background:#0e1116;color:#dfe6f0;font:14px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:26px 22px 60px}h1{font-size:19px;margin:0 0 4px;font-weight:600}.sub{color:#7d8797;font-size:12px;margin-bottom:18px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px}.card{background:#161b24;border:1px solid #232a36;border-radius:10px;padding:13px 16px}
.card .k{color:#7d8797;font-size:12px}.card .v{font-size:24px;font-weight:600;margin-top:2px}.bar{height:10px;background:#1c2230;border-radius:6px;overflow:hidden;margin:6px 0 16px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2f81f7,#39d353);width:__BAR__%}table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:6px 10px;border-bottom:1px solid #1f2632;text-align:left}th{color:#7d8797;font-weight:500;font-size:12px}.ok{color:#39d353}.bad{color:#f85149}</style></head>
<body><div class="wrap"><h1>v4 资产补齐：铜层截图 PNG + 网表实体</h1>
<div class="sub">按 层数↓ → 走线数↓ 顺序处理 ｜ 20 秒刷新 ｜ __TIME__</div>
<div class="cards"><div class="card"><div class="k">计划</div><div class="v">__TOTAL__</div></div><div class="card"><div class="k">已完成</div><div class="v">__DONE__</div></div>
<div class="card"><div class="k">成功</div><div class="v ok">__OK__</div></div><div class="card"><div class="k">失败</div><div class="v bad">__BAD__</div></div></div>
<div class="bar"><i></i></div><div class="sub">平均 __AVG__s/块 ｜ 已用 __ELAPSED__ ｜ 预计剩余 __ETA__ ｜ 失败分布 __FAILS__</div>
<table><thead><tr><th>#</th><th>工程</th><th>层</th><th>截图数</th><th>网表元件</th><th>状态</th><th>秒</th></tr></thead><tbody>__RECENT__</tbody></table></div></body></html>"""


def render(total, recs):
    ok = [r for r in recs if r.get("ok")]
    bad = [r for r in recs if not r.get("ok")]
    n = len(recs)
    secs = [r.get("sec") for r in recs if r.get("sec")]
    avg = round(sum(secs) / len(secs), 1) if secs else 0
    el = time.time() - T_START
    eta = ((max(0, total - n)) * avg) / 60 if avg else 0
    fmt = lambda s: "%d小时%02d分" % (int(s // 3600), int((s % 3600) // 60))
    bar = int(100 * n / max(1, total))
    rows = []
    for i, r in enumerate(reversed(recs[-28:]), 1):
        stt = '<span class="ok">ok</span>' if r.get("ok") else '<span class="bad">fail:%s</span>' % r.get("stage")
        rows.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            n - i + 1, (r.get("name") or "")[:26], r.get("copper_layers") or "-", len(r.get("layers") or []),
            (r.get("net") or {}).get("comps") or "-", stt, r.get("sec") or "-"))
    html = (HTML.replace("__BAR__", str(bar)).replace("__TOTAL__", str(total)).replace("__DONE__", str(n))
            .replace("__OK__", str(len(ok))).replace("__BAD__", str(len(bad))).replace("__AVG__", str(avg))
            .replace("__ELAPSED__", fmt(el)).replace("__ETA__", fmt(eta * 60)).replace("__RECENT__", "".join(rows))
            .replace("__FAILS__", str(dict(Counter((r.get("stage") or "?") for r in bad)))).replace("__TIME__", time.strftime("%Y-%m-%d %H:%M:%S")))
    PAGE.write_text(html, encoding="utf-8")


def main():
    args = sys.argv[1:]
    min_layers, limit = 0, 100000
    i = 0
    while i < len(args):
        if args[i] == "--min-layers":
            min_layers = int(args[i + 1]); i += 2
        elif args[i] == "--limit":
            limit = int(args[i + 1]); i += 2
        else:
            i += 1
    recs_src = [json.loads(l) for l in open(SRC, encoding="utf-8") if l.strip()]
    cand = [r for r in recs_src if r.get("ok")]
    cand.sort(key=lambda r: (-(r.get("copper_layers") or 0), -(r.get("tracks") or 0)))
    if min_layers:
        cand = [r for r in cand if (r.get("copper_layers") or 0) >= min_layers]
    done = {}
    if INDEX.exists():
        for l in open(INDEX, encoding="utf-8"):
            try:
                r = json.loads(l)
                if r.get("ok"):
                    done[r["uuid"]] = r
            except Exception:
                pass
    todo = [r for r in cand if r["uuid"] not in done][:limit]
    print("候选 %d，已补齐 %d，本批待跑 %d" % (len(cand), len(done), len(todo)), flush=True)
    if not SID:
        new_session()
    print("SID", SID, flush=True)
    warm()
    render(len(todo), list(done.values())[-30:])
    n_sess = 0; t_sess = time.time()
    with open(INDEX, "a", encoding="utf-8") as fp:
        for i, r in enumerate(todo, 1):
            if r["uuid"] in done:
                continue
            out = export_one(r["uuid"], r.get("name", ""), r)
            if (not out.get("ok")) and ("SESSION_DEAD" in str(out.get("err")) or "尚未登录" in str(out.get("err"))):
                print("[%s] 会话异常，重开重试" % time.strftime("%H:%M:%S"), flush=True)
                new_session(); time.sleep(2); warm()
                out = export_one(r["uuid"], r.get("name", ""), r)
                n_sess = 0; t_sess = time.time()
            out["cat"] = r.get("cat", "")
            fp.write(json.dumps(out, ensure_ascii=False) + "\n"); fp.flush()
            done[r["uuid"]] = out
            render(len(todo), list(done.values())[-60:])
            print("%d/%d [%ss] %s | L%s | ok=%s layers=%d net=%s errs=%s" % (
                i, len(todo), out.get("sec"), (r.get("name") or "")[:22], r.get("copper_layers"), out.get("ok"),
                len(out.get("layers") or []), (out.get("net") or {}).get("comps"), str(out.get("errs"))[:80]), flush=True)
            n_sess += 1
            if n_sess >= RESTART_EVERY or (time.time() - t_sess) > RESTART_AFTER_SEC:
                new_session(); warm(); n_sess = 0; t_sess = time.time()
    print("完成", flush=True)


if __name__ == "__main__":
    main()
