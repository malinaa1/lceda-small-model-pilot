import json, subprocess
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
d = json.loads((ROOT / "reports/eval_layered48_3way.json").read_text(encoding="utf-8"))
print("top keys:", list(d.keys()))
res = d.get("results", d)
print("model keys:", list(res.keys()) if isinstance(res, dict) else type(res))
if isinstance(res, dict):
    for k, v in res.items():
        if isinstance(v, dict):
            print(k, "inner keys:", list(v.keys())[:12])
            s = v.get("summary")
            if s:
                print("  summary:", json.dumps(s, ensure_ascii=False)[:500])

# check ext v2 partial & process alive
p2 = ROOT / "reports/external_bench/mix_v2.partial.json"
if p2.exists():
    pd = json.loads(p2.read_text(encoding="utf-8"))
    print("mix_v2 partial count:", len(pd.get("details", pd)) if isinstance(pd, dict) else "list")

ps = "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*eval_external_suite.py*' -and $_.CommandLine -notlike '*Win32_Process*' } | Select-Object ProcessId, CreationDate"
r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
print("running ext procs:\n", r.stdout)
