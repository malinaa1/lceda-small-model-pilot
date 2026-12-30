# -*- coding: utf-8 -*-
"""批量剖解：open_project -> open_pcb -> pcb_stats -> 追加 fingerprints_client.jsonl"""
import csv, json, subprocess, sys, time
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
SID = "74f458f8-6251-4b14-9dc8-f8d44c2035ac"
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OPEN = ROOT / "actions/scripts/open_project.js"
OPEN_PCB = ROOT / "actions/scripts/open_pcb.js"
STATS = ROOT / "actions/scripts/pcb_stats.js"
OUT = ROOT / "data/oshwhub/fingerprints_client.jsonl"

def cli(js, args=None, timeout=180000):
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
    return {"ok": False, "error": (p.stdout or "")[-300:] + (p.stderr or "")[-300:]}

def dissect(uuid, name=""):
    r1 = cli(OPEN, {"project_uuid": uuid})
    if not r1.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "open", "err": str(r1)[:200]}
    r2 = cli(OPEN_PCB, {"project_uuid": uuid})
    r3 = cli(STATS)
    if not r3.get("ok"):
        return {"uuid": uuid, "name": name, "ok": False, "stage": "stats", "err": str(r3)[:200]}
    v = r3.get("value") or {}
    v.update({"uuid": uuid, "name": name, "ok": True, "source_kind": "client_cli", "ts": int(time.time())})
    return v

if __name__ == "__main__":
    cf = ROOT / "data/oshwhub/sample_400.csv"
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    start = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    rows = list(csv.DictReader(open(cf, encoding="utf-8-sig")))
    done = set()
    if OUT.exists():
        for ln in open(OUT, encoding="utf-8"):
            try: done.add(json.loads(ln)["uuid"])
            except Exception: pass
    todo = [r for r in rows if r["uuid"] not in done][start:start + limit]
    print(f"待跑 {len(todo)} / 总 {len(rows)}，已入库 {len(done)}")
    with open(OUT, "a", encoding="utf-8") as fp:
        for r in todo:
            t0 = time.time()
            rec = dissect(r["uuid"], r["name"])
            rec["cat"] = r.get("cat", "")
            fp.write(json.dumps(rec, ensure_ascii=False) + "\n"); fp.flush()
            print(f"[{time.time()-t0:.0f}s] {r['name'][:22]:24s} ok={rec.get('ok')} tracks={rec.get('tracks')} vias={rec.get('vias')} comps={rec.get('components')} 45={rec.get('angle_ok_ratio')}")
