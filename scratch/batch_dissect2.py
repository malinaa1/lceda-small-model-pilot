# -*- coding: utf-8 -*-
"""批量剖解（CLI 直读）：open_project -> 找 PCB 文档 uuid -> 激活 -> 读图元 -> 统计 -> jsonl"""
import csv, json, subprocess, sys, time
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
SID = "74f458f8-6251-4b14-9dc8-f8d44c2035ac"
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OPEN = ROOT / "actions/scripts/open_project.js"
STATS = ROOT / "actions/scripts/pcb_stats_v2.js"
OUT = ROOT / "data/oshwhub/fingerprints_client.jsonl"
CSV = ROOT / "data/oshwhub/sample_400.csv"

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
    return {"ok": False, "error": ((p.stdout or "") + (p.stderr or ""))[-200:]}

def dissect(uuid, name=""):
    t0 = time.time()
    r1 = cli(OPEN, {"project_uuid": uuid})
    if not r1.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "open", "err": str(r1.get("error"))[:160], "sec": round(time.time()-t0,1)}
    v = cli(STATS)
    val = v.get("value") or {}
    st = val.get("stats")
    if not v.get("ok") or not st:
        return {"uuid": uuid, "name": name, "ok": False, "stage": "stats", "err": str(v.get("error"))[:160], "cands": val.get("cands"), "sec": round(time.time()-t0,1)}
    st.update({"uuid": uuid, "name": name, "ok": True, "pcb_uuid": val.get("picked"), "sec": round(time.time()-t0,1)})
    return st

if __name__ == "__main__":
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    rows = list(csv.DictReader(open(CSV, encoding="utf-8-sig")))
    done = set()
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try: done.add(json.loads(ln)["uuid"])
            except Exception: pass
    todo = [r for r in rows if r["uuid"] not in done][:limit]
    print(f"开始：总 {len(rows)}，已入库 {len(done)}，本批 {len(todo)}", flush=True)
    okn = 0
    with open(OUT, "a", encoding="utf-8") as fp:
        for i, r in enumerate(todo, 1):
            rec = dissect(r["uuid"], r["name"])
            rec["cat"] = r.get("cat", "")
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n"); fp.flush()
            if rec.get("ok"): okn += 1
            print(f"{i}/{len(todo)} [{rec.get('sec')}s] {r['name'][:20]:22s} ok={rec.get('ok')} T={rec.get('tracks')} V={rec.get('vias')} C={rec.get('components')} P={rec.get('pours')}/{rec.get('poured')}", flush=True)
    print(f"完成：成功 {okn}/{len(todo)}", flush=True)
