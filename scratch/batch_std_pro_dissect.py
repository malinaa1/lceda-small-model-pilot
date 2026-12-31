# -*- coding: utf-8 -*-
"""标准版 150 条迁移后的专业版工程：headless 剖解（复用 batch_v4_pro 的 cli/dissect）。
读 data/oshwhub/std_pipeline.json 中有 pro_uuid 的条目 → data/oshwhub/fingerprints_std_v4.jsonl
用法: python scratch/batch_std_pro_dissect.py [limit]
"""
import html, json, sys, time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import batch_v4_pro as B

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PIPE = ROOT / "data/oshwhub/std_pipeline.json"
OUT = ROOT / "data/oshwhub/fingerprints_std_v4.jsonl"
QUEUE = ROOT / "data/oshwhub/failed_queue_std_pro.json"
PAGE = ROOT / "reports/progress_std_pro.html"
T0 = time.time()
RESTART_EVERY = 6
RESTART_AFTER_SEC = 360


def render(total, recs):
    ok = [r for r in recs if r.get("ok")]
    bad = [r for r in recs if not r.get("ok")]
    n = len(recs)
    rate = (len(ok) * 100 // max(1, n)) if n else 0
    secs = [r.get("sec") for r in recs if r.get("sec")]
    avg = round(sum(secs) / len(secs), 1) if secs else 0
    el = time.time() - T0
    eta = (max(0, total - n) * avg) / 60 if avg else 0
    fmt = lambda s: "%d小时%02d分" % (int(s // 3600), int((s % 3600) // 60))
    rows = []
    for i, r in enumerate(reversed(recs[-30:]), 1):
        stt = '<span style="color:#39d353">ok</span>' if r.get("ok") else '<span style="color:#f85149">fail:%s</span>' % html.escape(str(r.get("stage") or "?"))
        rows.append("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            n - i + 1, html.escape((r.get("name") or "")[:26]), stt, r.get("tracks") or "-", r.get("vias") or "-",
            r.get("copper_layers") or "-", r.get("sec") or "-"))
    page = """<!doctype html><html lang="zh"><head><meta charset="utf-8"><meta http-equiv="refresh" content="20">
<title>标准版迁移 · 专业版剖解进度</title><style>body{margin:0;background:#0e1116;color:#dfe6f0;font:14px/1.6 "Segoe UI","Microsoft YaHei",sans-serif}
.wrap{max-width:1000px;margin:0 auto;padding:24px 20px 50px}h1{font-size:19px;margin:0 0 4px}.sub{color:#7d8797;font-size:12px;margin-bottom:14px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:12px}.card{background:#161b24;border:1px solid #232a36;border-radius:10px;padding:12px 15px}
.card .k{color:#7d8797;font-size:12px}.card .v{font-size:23px;font-weight:600}.bar{height:10px;background:#1c2230;border-radius:6px;overflow:hidden;margin:4px 0 14px}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#2f81f7,#39d353);width:__BAR__%%}
table{width:100%%;border-collapse:collapse;font-size:13px}th,td{padding:6px 10px;border-bottom:1px solid #1f2632;text-align:left}th{color:#7d8797;font-weight:500;font-size:12px}</style></head>
<body><div class="wrap"><h1>标准版 150 → 深复制克隆 → 迁移专业版 → 批量剖解</h1>
<div class="sub">桌面 headless openProject → PCB 图元 + 焊盘 + 层叠 + 原理图网表 ｜ 20 秒自动刷新 ｜ __TIME__</div>
<div class="cards"><div class="card"><div class="k">计划总数</div><div class="v">__TOTAL__</div></div>
<div class="card"><div class="k">已跑</div><div class="v">__DONE__</div></div>
<div class="card"><div class="k">成功</div><div class="v" style="color:#39d353">__OK__</div></div>
<div class="card"><div class="k">失败</div><div class="v" style="color:#f85149">__BAD__</div></div></div>
<div class="bar"><i></i></div><div class="sub">成功率 __RATE__%% ｜ 平均 __AVG__s/块 ｜ 已用 __ELAPSED__ ｜ 预计剩余 __ETA__ ｜ 失败分布 __FAILS__</div>
<table><thead><tr><th>#</th><th>工程</th><th>状态</th><th>走线</th><th>过孔</th><th>层</th><th>秒</th></tr></thead><tbody>__RECENT__</tbody></table>
</div></body></html>"""
    page = (page.replace("__BAR__", str(rate)).replace("__TOTAL__", str(total)).replace("__DONE__", str(n))
            .replace("__OK__", str(len(ok))).replace("__BAD__", str(len(bad))).replace("__RATE__", str(rate))
            .replace("__AVG__", str(avg)).replace("__ELAPSED__", fmt(el)).replace("__ETA__", fmt(eta * 60))
            .replace("__FAILS__", html.escape(str(dict(Counter((r.get("stage") or "?") for r in bad)))))
            .replace("__RECENT__", "".join(rows)).replace("__TIME__", time.strftime("%Y-%m-%d %H:%M:%S")))
    PAGE.write_text(page, encoding="utf-8")


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    pipe = json.load(open(PIPE, encoding="utf-8"))
    items = [(src, v) for src, v in pipe.items() if v.get("pro_uuid")]
    done_ok = set()
    recs = []
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try:
                r = json.loads(ln); recs.append(r)
                if r.get("ok"):
                    done_ok.add(r["uuid"])
            except Exception:
                pass
    todo = [(s, v) for s, v in items if v["pro_uuid"] not in done_ok][:limit]
    print("迁移总数 %d，已 ok %d，本批待跑 %d" % (len(items), len(done_ok), len(todo)), flush=True)
    B.new_session()
    print("SID", B.SID, flush=True)
    B.warm()
    render(len(items), recs)
    n_sess = 0; t_sess = time.time(); fails = []
    with open(OUT, "a", encoding="utf-8") as fp:
        for i, (src, v) in enumerate(todo, 1):
            uid = v["pro_uuid"]
            rec = B.dissect(uid, v.get("name", ""), "标准版迁移")
            if (not rec.get("ok")) and ("SESSION_DEAD" in str(rec.get("err")) or "尚未登录" in str(rec.get("err"))):
                print("[%s] 会话异常，重开重试" % time.strftime("%H:%M:%S"), flush=True)
                B.new_session(); time.sleep(2); B.warm()
                rec = B.dissect(uid, v.get("name", ""), "标准版迁移")
                n_sess = 0; t_sess = time.time()
            rec["src_uuid"] = src; rec["pro_name"] = v.get("pro_name", ""); rec["via"] = "std_migrate"
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n"); fp.flush()
            recs.append(rec)
            if not rec.get("ok"):
                fails.append({"uuid": uid, "name": v.get("name", ""), "stage": rec.get("stage"), "err": rec.get("err")})
            render(len(items), recs)
            print("%d/%d [%ss] %s | ok=%s T=%s V=%s L=%s SCH=%s %s" % (
                i, len(todo), rec.get("sec"), (v.get("name") or "")[:22], rec.get("ok"),
                rec.get("tracks"), rec.get("vias"), rec.get("copper_layers"), rec.get("sch_components"),
                "" if rec.get("ok") else (rec.get("stage") or ""), ), flush=True)
            n_sess += 1
            if n_sess >= RESTART_EVERY or (time.time() - t_sess) > RESTART_AFTER_SEC:
                B.new_session(); B.warm(); n_sess = 0; t_sess = time.time()
    QUEUE.write_text(json.dumps(fails, ensure_ascii=False, indent=1), encoding="utf-8")
    print("完成：成功 %d 失败 %d" % (len([r for r in recs if r.get("ok")]), len(fails)), flush=True)


if __name__ == "__main__":
    main()
