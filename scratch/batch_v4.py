# -*- coding: utf-8 -*-
"""v3 无人值守批量剖解：PCB图元 + 焊盘 + 层叠 + 原理图网表，实时写网页进度页。"""
import csv, json, os, statistics as st, subprocess, sys, time
from collections import Counter, defaultdict
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
SID = os.environ.get("LCEDA_SID", "77e2feb9-d79b-42a3-8753-ce586bddabc5")
PROTECT_SID = "f2f7bb87-2ec1-4ee1-9847-8690c5204b84"  # 用户手动登录的可见窗口，永不 close


def new_session():
    """render 进程 OOM 后旧 session 会 SESSION_DEAD，此函数开一个全新的 headless 会话。"""
    global SID
    old = SID
    try:
        if old != PROTECT_SID:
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
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OPEN = ROOT / "actions/scripts/open_project.js"
STATS = ROOT / "actions/scripts/pcb_stats_v4.js"
OUT = ROOT / "data/oshwhub/fingerprints_v4.jsonl"
CSV = ROOT / "data/oshwhub/sample_400.csv"
REPORT = ROOT / "reports/dissect_report_v3.md"
PAGE = ROOT / "reports/progress.html"


def cli(js, args=None, timeout=120000):
    cmd = [EXE, "invoke", "--session", SID, "--code-file", str(js), "--timeout", str(timeout)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{") and '"ok"' in line:
            try:
                return json.loads(line)
            except Exception:
                pass
    return {"ok": False, "error": ((p.stdout or "") + (p.stderr or ""))[-160:]}


def dissect(uuid, name=""):
    t0 = time.time()
    r1 = cli(OPEN, {"project_uuid": uuid})
    if not r1.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "open",
                "err": str(r1.get("error"))[:140], "sec": round(time.time() - t0, 1)}
    v = cli(STATS, timeout=150000)
    val = v.get("value") or {}
    s = val.get("stats")
    ex = val.get("extra") or {}
    if not v.get("ok") or not s:
        rec = {"uuid": uuid, "name": name, "ok": False, "stage": "stats",
               "err": str(v.get("error"))[:140], "cands": val.get("cands"),
               "sec": round(time.time() - t0, 1)}
        # 即使没有 PCB，网表/层叠也可能拿到，照样存
        if ex.get("sch_components") or ex.get("copper_layers"):
            rec["ok"] = True
            rec["sch_only"] = True
            rec.update({k: ex.get(k) for k in ("copper_layers", "stackup", "pads",
                                               "sch_components", "sch_nets", "netlist_bytes", "netlist_ver")})
        return rec
    s.update({"uuid": uuid, "name": name, "ok": True, "pcb_uuid": val.get("picked"),
              "sec": round(time.time() - t0, 1)})
    nt = val.get("net") or {}
    s["sch_components"] = nt.get("components")
    s["sch_nets"] = nt.get("nets")
    s["sch_pages"] = nt.get("sch_pages")
    s["netlist_bytes"] = nt.get("bytes")
    s["angle_bad"] = s.get("angle_bad")
    for k in ("copper_layers", "stackup", "pads", "sch_components", "sch_nets",
              "netlist_bytes", "netlist_ver", "pad_keys", "netlist_err", "netlist_err2"):
        if k in ex:
            s[k] = ex[k]
    return s


HTML = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="15">
<title>LCEDA-PILOT 剖解进度</title>
<style>
body{margin:0;background:#0e1116;color:#dfe6f0;font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 22px 60px}
h1{font-size:20px;margin:0 0 4px;font-weight:600;letter-spacing:.5px}
.sub{color:#7d8797;font-size:12px;margin-bottom:22px}
.cards{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:18px}
.card{background:#161b24;border:1px solid #232a36;border-radius:10px;padding:14px 16px}
.card .k{color:#7d8797;font-size:12px}
.card .v{font-size:24px;font-weight:600;margin-top:2px}
.bar{height:10px;background:#1c2230;border-radius:6px;overflow:hidden;margin:6px 0 22px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2f81f7,#39d353);width:__BAR__%}
h2{font-size:15px;margin:26px 0 10px;color:#aab6c8;font-weight:600}
table{width:100%;border-collapse:collapse;font-size:13px}
th,td{padding:7px 10px;border-bottom:1px solid #1f2632;text-align:left}
th{color:#7d8797;font-weight:500;font-size:12px}
tr:hover td{background:#141922}
.ok{color:#39d353}.bad{color:#f85149}.mut{color:#6b7686}
</style></head><body><div class="wrap">
<h1>嘉立创EDA 成品板批量剖解 · v4</h1>
<div class="sub">PCB图元 + 焊盘 + 层叠 + 原理图网表 ｜ 页面每 15 秒自动刷新 ｜ __TIME__</div>
<div class="cards">
<div class="card"><div class="k">总任务</div><div class="v">__TOTAL__</div></div>
<div class="card"><div class="k">已跑</div><div class="v">__DONE__</div></div>
<div class="card"><div class="k">成功</div><div class="v ok">__OK__</div></div>
<div class="card"><div class="k">失败</div><div class="v bad">__BAD__</div></div>
<div class="card"><div class="k">成功率</div><div class="v">__RATE__%</div></div>
</div>
<div class="bar"><i></i></div>
<div class="sub">平均单块 __AVG__ 秒 ｜ 已用 __ELAPSED__ ｜ 预计剩余 __ETA__</div>
__CATS__
<h2>最近 30 块</h2>
<table><thead><tr><th>#</th><th>工程</th><th>状态</th><th>走线</th><th>过孔</th><th>层数</th><th>网表元件</th><th>耗时s</th></tr></thead>
<tbody>__RECENT__</tbody></table>
<div class="sub" style="margin-top:26px">失败分布：__FAILS__</div>
</div></body></html>"""


def render(total, recs, t_start):
    ok = [r for r in recs if r.get("ok")]
    bad = [r for r in recs if not r.get("ok")]
    n = len(recs)
    rate = (len(ok) * 100 // max(1, n)) if n else 0
    secs = [r.get("sec") for r in recs if r.get("sec")]
    avg = round(sum(secs) / len(secs), 1) if secs else 0
    el = time.time() - t_start
    left = max(0, total - n)
    eta = (left * avg) / 60 if avg else 0
    fmt = lambda s: "%d 小时 %d 分" % (int(s // 3600), int((s % 3600) // 60))

    by = defaultdict(list)
    for r in ok:
        if r.get("tracks"):
            by[r.get("cat") or "其他"].append(r)
    rows = []
    for cat, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        lay = [x["copper_layers"] for x in rs if x.get("copper_layers")]
        seg = [x["seg_p50"] for x in rs if x.get("seg_p50")]
        via = [x.get("vias") or 0 for x in rs]
        sch = [x["sch_components"] for x in rs if x.get("sch_components")]
        rows.append("<tr><td>%s</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            cat, len(rs),
            round(st.mean([x["angle_ok_ratio"] for x in rs if x.get("angle_ok_ratio") is not None]), 2) if rs else "-",
            round(st.median(seg), 1) if seg else "-",
            round(st.median(via), 0) if via else "-",
            round(st.mean(sch), 0) if sch else "-"))
    cats = ""
    if rows:
        cats = ("<h2>分品类</h2><table><thead><tr><th>品类</th><th>n</th>"
                "<th>45°合规</th><th>段长p50</th><th>过孔中位</th><th>网表元件均值</th>"
                "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>")

    rec_rows = []
    for i, r in enumerate(reversed(recs[-30:]), 1):
        stt = '<span class="ok">ok</span>' if r.get("ok") else '<span class="bad">fail</span>'
        if r.get("sch_only"):
            stt = '<span class="mut">仅原理图</span>'
        rec_rows.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            n - i + 1, (r.get("name") or "")[:26], stt,
            r.get("tracks") or "-", r.get("vias") or "-",
            r.get("copper_layers") or "-", r.get("sch_components") or "-", r.get("sec") or "-"))

    html = (HTML.replace("__BAR__", str(rate)).replace("__TOTAL__", str(total))
            .replace("__DONE__", str(n)).replace("__OK__", str(len(ok)))
            .replace("__BAD__", str(len(bad))).replace("__RATE__", str(rate))
            .replace("__AVG__", str(avg)).replace("__ELAPSED__", fmt(el))
            .replace("__ETA__", fmt(eta * 60)).replace("__CATS__", cats)
            .replace("__RECENT__", "".join(rec_rows))
            .replace("__FAILS__", str(dict(Counter((r.get("stage") or "?") for r in bad))))
            .replace("__TIME__", time.strftime("%Y-%m-%d %H:%M:%S")))
    PAGE.parent.mkdir(exist_ok=True, parents=True)
    PAGE.write_text(html, encoding="utf-8")


def md_report(tag, recs):
    ok = [r for r in recs if r.get("ok")]
    bad = [r for r in recs if not r.get("ok")]
    lines = ["## 快照 %s（%s）" % (tag, time.strftime("%Y-%m-%d %H:%M")), "",
             "- 已跑 %d，成功 %d，失败 %d（成功率 %.0f%%）" % (len(recs), len(ok), len(bad), len(ok) * 100 / max(1, len(recs))),
             "- 失败分布 %s" % dict(Counter((r.get("stage") or "?") for r in bad)), ""]
    with open(REPORT, "a", encoding="utf-8") as fp:
        fp.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    done = set()
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try:
                done.add(json.loads(ln)["uuid"])
            except Exception:
                pass
    todo = [r for r in rows][:limit]
    recs = []
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try:
                recs.append(json.loads(ln))
            except Exception:
                pass
    t_start = time.time()
    print("开始 v3：总 %d，已入库 %d，本批 %d" % (len(rows), len(done), len(todo)), flush=True)
    render(len(todo), recs, t_start)
    okn = 0
    n_since = 0
    RESTART_EVERY = 10      # 每 10 块换一个全新 session，避免 render 进程 OOM
    RESTART_AFTER_SEC = 600  # 或同一会话跑超 10 分钟也换
    t_sess = time.time()
    with open(OUT, "a", encoding="utf-8") as fp:
        for i, r in enumerate(todo, 1):
            if r["uuid"] in done:
                continue
            rec = dissect(r["uuid"], r["name"])
            if (not rec.get("ok")) and "SESSION_DEAD" in str(rec.get("err")):
                print("[%s] SESSION_DEAD，重开会话后重试本块" % time.strftime("%H:%M:%S"), flush=True)
                new_session(); time.sleep(2)
                rec = dissect(r["uuid"], r["name"])
            rec["cat"] = r.get("cat", "")
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fp.flush()
            recs.append(rec)
            if rec.get("ok"):
                okn += 1
            n_since += 1
            print("%d/%d [%ss] %s ok=%s T=%s V=%s L=%s SCH=%s" % (
                i, len(todo), rec.get("sec"), r["name"][:20], rec.get("ok"),
                rec.get("tracks"), rec.get("vias"), rec.get("copper_layers"),
                rec.get("sch_components")), flush=True)
            render(len(todo), recs, t_start)
            if i % 100 == 0:
                md_report("第 %d 块" % i, recs)
            if n_since >= RESTART_EVERY or (time.time() - t_sess) > RESTART_AFTER_SEC:
                new_session(); n_since = 0; t_sess = time.time()
    md_report("完成", recs)
    print("完成：成功 %d" % okn, flush=True)


