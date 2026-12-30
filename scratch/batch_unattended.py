# -*- coding: utf-8 -*-
"""无人值守批量剖解：每 100 块自动写一次统计报告，跑完再写总表。"""
import csv, json, statistics as st, subprocess, sys, time
from collections import Counter, defaultdict
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
SID = "74f458f8-6251-4b14-9dc8-f8d44c2035ac"
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OPEN = ROOT / "actions/scripts/open_project.js"
STATS = ROOT / "actions/scripts/pcb_stats_v2.js"
OUT = ROOT / "data/oshwhub/fingerprints_client.jsonl"
CSV = ROOT / "data/oshwhub/sample_400.csv"
REPORT = ROOT / "reports/dissect_report.md"

def cli(js, args=None, timeout=180000):
    cmd = [EXE, "invoke", "--session", SID, "--code-file", str(js), "--timeout", str(timeout)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{") and '"ok"' in line:
            try: return json.loads(line)
            except Exception: pass
    return {"ok": False, "error": ((p.stdout or "") + (p.stderr or ""))[-160:]}

def dissect(uuid, name=""):
    t0 = time.time()
    r1 = cli(OPEN, {"project_uuid": uuid})
    if not r1.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "open", "err": str(r1.get("error"))[:140], "sec": round(time.time()-t0,1)}
    v = cli(STATS); val = v.get("value") or {}; s = val.get("stats")
    if not v.get("ok") or not s:
        return {"uuid": uuid, "name": name, "ok": False, "stage": "stats", "err": str(v.get("error"))[:140], "cands": val.get("cands"), "sec": round(time.time()-t0,1)}
    s.update({"uuid": uuid, "name": name, "ok": True, "pcb_uuid": val.get("picked"), "sec": round(time.time()-t0,1)})
    return s

def report(tag):
    recs = [json.loads(l) for l in open(OUT, encoding="utf-8") if l.strip()]
    ok = [r for r in recs if r.get("ok") and (r.get("tracks") or 0) > 0]
    bad = [r for r in recs if not r.get("ok")]
    by = defaultdict(list)
    for r in ok: by[r.get("cat") or "其他"].append(r)
    lines = [f"## 快照 {tag}（{time.strftime('%Y-%m-%d %H:%M')}）", "",
             f"- 已尝试 {len(recs)}，可用 {len(ok)}，失败 {len(bad)}（成功率 {len(ok)/max(1,len(recs)):.0%}）",
             f"- 失败分布 {dict(Counter((r.get('stage') or '?') for r in bad))}", "",
             "| 品类 | n | 45°均值 | 转角/千mil | 段长p50 | 过孔中位 | 铺铜填充率 |",
             "|---|---|---|---|---|---|---|"]
    for cat, rs in sorted(by.items(), key=lambda kv: -len(kv[1])):
        a45 = [x["angle_ok_ratio"] for x in rs if x.get("angle_ok_ratio") is not None]
        turn = [x["angle_bad"]*1000.0/x["total_len_mil"] for x in rs if (x.get("total_len_mil") or 0) > 0 and x.get("angle_bad") is not None]
        seg = [x["seg_p50"] for x in rs if x.get("seg_p50")]
        via = [x.get("vias") or 0 for x in rs]
        pr = [(x.get("poured") or 0)/x["pours"] for x in rs if (x.get("pours") or 0) > 0]
        f = lambda v, p=0: round(p(v), 2) if v else "-"
        lines.append(f"| {cat} | {len(rs)} | {f(a45, st.mean) if a45 else '-'} | {f(turn, st.mean) if turn else '-'} | {f(seg, st.median) if seg else '-'} | {f(via, st.median) if via else '-'} | {f(pr, st.mean) if pr else '-'} |")
    lines.append("")
    text = "\n".join(lines)
    REPORT.parent.mkdir(exist_ok=True, parents=True)
    if tag == "init":
        REPORT.write_text("# 成品板批量剖解报告\n\n" + text, encoding="utf-8")
    else:
        with open(REPORT, "a", encoding="utf-8") as fp:
            fp.write("\n" + text + "\n")
    print(text, flush=True)

if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    done = set()
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try: done.add(json.loads(ln)["uuid"])
            except Exception: pass
    todo = [r for r in rows if r["uuid"] not in done][:limit]
    print(f"开始：总 {len(rows)}，已入库 {len(done)}，本批 {len(todo)}", flush=True)
    report("init")
    okn = 0
    with open(OUT, "a", encoding="utf-8") as fp:
        for i, r in enumerate(todo, 1):
            rec = dissect(r["uuid"], r["name"]); rec["cat"] = r.get("cat", "")
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n"); fp.flush()
            if rec.get("ok"): okn += 1
            print(f"{i}/{len(todo)} [{rec.get('sec')}s] {r['name'][:20]:22s} ok={rec.get('ok')} T={rec.get('tracks')} V={rec.get('vias')}", flush=True)
            if i % 100 == 0:
                report(f"第 {i} 块")
    report("完成"); print(f"完成：成功 {okn}/{len(todo)}", flush=True)
