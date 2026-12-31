# -*- coding: utf-8 -*-
import json, os, subprocess, sys

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
sid, js = sys.argv[1], sys.argv[2]
cmd = [EXE, "invoke", "--session", sid, "--code-file", js, "--timeout", "180000"]
if len(sys.argv) > 3:
    arg = sys.argv[3]
    if arg.endswith(".json") and os.path.exists(arg):
        arg = open(arg, encoding="utf-8").read()
    cmd += ["--args", arg]
p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
for ln in p.stdout.splitlines():
    s = ln.strip()
    if s.startswith("{") and '"ok"' in s:
        o = json.loads(s)
        v = o.get("value")
        print("ok=", o.get("ok"), "err=", str(o.get("error"))[:200])
        if isinstance(v, dict):
            for k, val in v.items():
                if k == "layers" and isinstance(val, list) and len(val) > 20:
                    print("layers(active):", [(x.get("id"), x.get("name")) for x in val if x.get("status") == 1][:20])
                else:
                    print(k, "=", str(val)[:900])
        else:
            print("value =", str(v)[:1500])
        break
else:
    print("RAW", (p.stdout or "")[-500:], (p.stderr or "")[-300:])
