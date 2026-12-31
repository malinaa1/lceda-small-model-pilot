# -*- coding: utf-8 -*-
"""v4 专业版直开批量剖解：读 pending_v4_types.json 中「专业版」工程，桌面 headless openProject 直接剖。
写 data/oshwhub/fingerprints_v4.jsonl，实时写 reports/progress_v4_pro.html。
用法：python scratch/batch_v4_pro.py [limit] [--kinds 专业版,unknown]
"""
import json, os, subprocess, sys, time
from collections import Counter
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
TYPES = ROOT / "data/oshwhub/pending_v4_types.json"
OUT = ROOT / "data/oshwhub/fingerprints_v4.jsonl"
QUEUE = ROOT / "data/oshwhub/failed_queue_v4_pro.json"
PAGE = ROOT / "reports/progress_v4_pro.html"
OPEN = ROOT / "actions/scripts/open_project.js"
STATS = ROOT / "scratch/pcb_stats_v4b.js"
PROBE = ROOT / "scratch/probe_user.js"
PROTECT_SID = os.environ.get("LCEDA_PROTECT_SID", "ddadad08-66b8-4fd4-baeb-df779ab0c84a")  # 用户可见会话，永不 close
SID = os.environ.get("LCEDA_SID", "")
RESTART_EVERY = 8
RESTART_AFTER_SEC = 420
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


def cli(js, args=None, timeout=150000):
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
        r = cli(PROBE, timeout=30000)
        time.sleep(3)
        return r.get("ok")
    except Exception:
        return False


def dissect(uuid, name, cat=""):
    t0 = time.time()
    r1 = cli(OPEN, {"project_uuid": uuid}, timeout=150000)
    if not r1.get("ok"):
        return {"uuid": uuid, "name": name, "cat": cat, "ok": False, "stage": "open",
                "err": str(r1.get("error") or r1.get("value"))[:140], "sec": round(time.time() - t0, 1)}
    v = cli(STATS, timeout=180000)
    val = v.get("value") or {}
    if v.get("ok") and val.get("stage") == "no_pcb":
        nt = val.get("net") or {}
        if nt.get("components"):
            return {"uuid": uuid, "name": name, "cat": cat, "ok": True, "sch_only": True, "stage": "sch_only",
                    "sch_components": nt.get("components"), "sch_nets": nt.get("nets"), "sch_pages": nt.get("sch_pages"),
                    "netlist_bytes": nt.get("bytes"), "netlist_ver": nt.get("version"),
                    "sec": round(time.time() - t0, 1)}
        return {"uuid": uuid, "name": name, "cat": cat, "ok": False, "stage": "no_pcb_no_net",
                "err": str(val.get("err_sch"))[:100], "sec": round(time.time() - t0, 1)}
    s = val.get("stats")
    if not v.get("ok") or not s:
        return {"uuid": uuid, "name": name, "cat": cat, "ok": False, "stage": "stats",
                "err": str(v.get("error"))[:140], "sec": round(time.time() - t0, 1)}
    s.update({"uuid": uuid, "name": name, "cat": cat, "ok": True, "pcb_uuid": val.get("picked"),
              "sec": round(time.time() - t0, 1)})
    nt = val.get("net") or {}
    s["sch_components"] = nt.get("components")
    s["sch_nets"] = nt.get("nets")
    s["sch_pages"] = nt.get("sch_pages")
    s["netlist_bytes"] = nt.get("bytes")
    if val.get("err_pcb"):
        s["err_pcb"] = val.get("err_pcb")
    return s


HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="20"><title>LCEDA-PILOT 专业版直开剖解进度</title>
<style>body{margin:0;background:#0e1116;color:#dfe6f0;font:14px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:26px 22px 60px}h1{font-size:19px;margin:0 0 4px;font-weight:600}
.sub{color:#7d8797;font-size:12px;margin-bottom:18px}.cards{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:14px}
.card{background:#161b24;border:1px solid #232a36;border-radius:10px;padding:13px 16px}.card .k{color:#7d8797;font-size:12px}
.card .v{font-size:24px;font-weight:600;margin-top:2px}.bar{height:10px;background:#1c2230;border-radius:6px;overflow:hidden;margin:6px 0 16px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2f81f7,#39d353);width:__BAR__%}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:6px 10px;border-bottom:1px solid #1f2632;text-align:left}
th{color:#7d8797;font-weight:500;font-size:12px}.ok{color:#39d353}.bad{color:#f85149}.mut{color:#8b98ab}</style></head>
<body><div class="wrap"><h1>专业版·直开批量剖解（pending 387 → 专业版 235）</h1>
<div class="sub">桌面 headless openProject → PCB 图元 + 焊盘 + 层叠 + 原理图网表 ｜ 20 秒自动刷新 ｜ __TIME__</div>
<div class="cards"><div class="card"><div class="k">计划总数</div><div class="v">__TOTAL__</div></div>
<div class="card"><div class="k">已跑</div><div class="v">__DONE__</div></div>
<div class="card"><div class="k">成功(含仅原理图)</div><div class="v ok">__OK__</div></div>
<div class="card"><div class="k">失败</div><div class="v bad">__BAD__</div></div>
<div class="card"><div class="k">成功率</div><div class="v">__RATE__%</div></div></div>
<div class="bar"><i></i></div><div class="sub">平均 __AVG__s/块 ｜ 已用 __ELAPSED__ ｜ 预计剩余 __ETA__ ｜ 失败分布 __FAILS__</div>
<table><thead><tr><th>#</th><th>工程</th><th>状态</th><th>走线</th><th>过孔</th><th>层</th><th>网表元件</th><th>秒</th></tr></thead><tbody>__RECENT__</tbody></table>
</div></body></html>"""


def render(total, recs):
    ok = [r for r in recs if r.get("ok")]
    bad = [r for r in recs if not r.get("ok")]
    n = len(recs)
    rate = (len(ok) * 100 // max(1, n)) if n else 0
    secs = [r.get("sec") for r in recs if r.get("sec")]
    avg = round(sum(secs) / len(secs), 1) if secs else 0
    el = time.time() - T_START
    eta = ((max(0, total - n)) * avg) / 60 if avg else 0
    fmt = lambda s: "%d小时%02d分" % (int(s // 3600), int((s % 3600) // 60))
    rows = []
    for i, r in enumerate(reversed(recs[-28:]), 1):
        if r.get("ok") and r.get("sch_only"):
            stt = '<span class="mut">仅原理图</span>'
        elif r.get("ok"):
            stt = '<span class="ok">ok</span>'
        else:
            stt = '<span class="bad">fail:%s</span>' % (r.get("stage") or "?")
        rows.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            n - i + 1, (r.get("name") or "")[:28], stt, r.get("tracks") or "-", r.get("vias") or "-",
            r.get("copper_layers") or "-", r.get("sch_components") or "-", r.get("sec") or "-"))
    html = (HTML.replace("__BAR__", str(rate)).replace("__TOTAL__", str(total)).replace("__DONE__", str(n))
            .replace("__OK__", str(len(ok))).replace("__BAD__", str(len(bad))).replace("__RATE__", str(rate))
            .replace("__AVG__", str(avg)).replace("__ELAPSED__", fmt(el)).replace("__ETA__", fmt(eta * 60))
            .replace("__FAILS__", str(dict(Counter((r.get("stage") or "?") for r in bad))))
            .replace("__RECENT__", "".join(rows)).replace("__TIME__", time.strftime("%Y-%m-%d %H:%M:%S")))
    PAGE.write_text(html, encoding="utf-8")


def main():
    args = [a for a in sys.argv[1:]]
    kinds = ["专业版"]
    limit = 100000
    i = 0
    while i < len(args):
        if args[i] == "--kinds":
            kinds = args[i + 1].split(","); i += 2
        else:
            try:
                limit = int(args[i])
            except Exception:
                pass
            i += 1
    types = json.load(open(TYPES, encoding="utf-8"))
    todo = [x for x in types if x.get("kind") in kinds][:limit]
    done = set()
    recs = []
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try:
                r = json.loads(ln)
                recs.append(r)
                done.add(r["uuid"])
            except Exception:
                pass
    # 已有失败记录不算完成，允许重跑；本轮只跳过已 ok 的
    done_ok = {r["uuid"] for r in recs if r.get("ok")}
    todo = [x for x in todo if x["uuid"] not in done_ok]
    print("专业版计划 %d 条，已 ok %d，本批待跑 %d" % (len(types), len(done_ok), len(todo)), flush=True)
    if not SID or "--new" in os.environ.get("BATCH_FLAGS", ""):
        new_session()
    print("SID", SID, flush=True)
    warm()
    render(len(todo), [r for r in recs if r.get("uuid") in {x["uuid"] for x in todo}] or recs[-60:])
    n_sess = 0
    t_sess = time.time()
    fails = []
    with open(OUT, "a", encoding="utf-8") as fp:
        for i, x in enumerate(todo, 1):
            uid = x["uuid"]
            rec = dissect(uid, x.get("name", ""), x.get("cat", ""))
            if (not rec.get("ok")) and ("SESSION_DEAD" in str(rec.get("err")) or "尚未登录" in str(rec.get("err"))):
                print("[%s] 会话异常(%s)，重开会话重试" % (time.strftime("%H:%M:%S"), str(rec.get("err"))[:30]), flush=True)
                new_session(); time.sleep(2); warm()
                rec = dissect(uid, x.get("name", ""), x.get("cat", ""))
                n_sess = 0; t_sess = time.time()
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n"); fp.flush()
            recs.append(rec)
            if not rec.get("ok"):
                fails.append({"uuid": uid, "name": x.get("name", ""), "stage": rec.get("stage"), "err": rec.get("err")})
            render(len(todo), recs[-60:])
            print("%d/%d [%ss] %s | ok=%s sch=%s T=%s V=%s L=%s SCH=%s" % (
                i, len(todo), rec.get("sec"), (x.get("name") or "")[:22], rec.get("ok"), bool(rec.get("sch_only")),
                rec.get("tracks"), rec.get("vias"), rec.get("copper_layers"), rec.get("sch_components")), flush=True)
            n_sess += 1
            if n_sess >= RESTART_EVERY or (time.time() - t_sess) > RESTART_AFTER_SEC:
                new_session(); warm(); n_sess = 0; t_sess = time.time()
    QUEUE.write_text(json.dumps(fails, ensure_ascii=False, indent=1), encoding="utf-8")
    print("完成：成功 %d 失败 %d" % (len([r for r in recs if r.get("ok")]), len(fails)), flush=True)


if __name__ == "__main__":
    main()
