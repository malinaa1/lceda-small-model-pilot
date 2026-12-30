import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from actions import executor

sid = sys.argv[1]
out_path = Path(sys.argv[2])

code = """
const drc = eda.pcb_Drc;
const r = await drc.checkDetailed();
return { state: r.state, totalCount: r.totalCount, violations: r.violations };
"""
r = executor.invoke(sid, code, {}, 300000)
if not r.get("ok"):
    print("INVOKE FAIL", r.get("error"))
    raise SystemExit(1)
v = r.get("value") or {}
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(v, ensure_ascii=False, indent=1), encoding="utf-8")

items = v.get("violations") or []
agg = {}
for it in items:
    k = (it.get("errorType"), it.get("ruleName"))
    agg[k] = agg.get(k, 0) + 1
print("state", v.get("state"), "total", v.get("totalCount"), "got", len(items))
for k, n in sorted(agg.items(), key=lambda x: -x[1]):
    print(f"{n:4d}  {k[0]} / {k[1]}")
