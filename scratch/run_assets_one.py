# -*- coding: utf-8 -*-
"""单块测试：open_project + export_assets"""
import json, os, subprocess, sys
EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
sid, uuid = sys.argv[1], sys.argv[2]
out = r"D:/MOD/LCEDA-PILOT/data/oshwhub/assets_test/" + uuid
os.makedirs(out, exist_ok=True)
ROOT = r"D:\MOD\LCEDA-PILOT"


def run(js, args, timeout=180000):
    cmd = [EXE, "invoke", "--session", sid, "--code-file", js, "--timeout", str(timeout),
           "--args", json.dumps(args, ensure_ascii=False)]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    for ln in p.stdout.splitlines():
        s = ln.strip()
        if s.startswith("{") and '"ok"' in s:
            return json.loads(s)
    return {"ok": False, "error": (p.stdout or "")[-200:]}


r1 = run(ROOT + r"\actions\scripts\open_project.js", {"project_uuid": uuid})
print("open ok=", r1.get("ok"), str(r1.get("error"))[:120])
if r1.get("ok"):
    r2 = run(ROOT + r"\scratch\export_assets.js", {"out_dir": out, "uuid": uuid}, 300000)
    v = r2.get("value") or {}
    print("export ok=", r2.get("ok"), "err=", str(r2.get("error"))[:150])
    print("name=", v.get("name"), "board=", v.get("board"))
    print("copper=", v.get("copper"))
    print("layers=", [(x.get("id"), x.get("name"), x.get("bytes"), x.get("saved")) for x in v.get("layers", [])])
    print("net=", v.get("net"))
    print("errs=", v.get("errs"))
