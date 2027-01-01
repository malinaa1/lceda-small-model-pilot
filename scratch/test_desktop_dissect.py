import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from actions import executor

SID = "ddadad08-66b8-4fd4-baeb-df779ab0c84a"
OPEN_JS = (ROOT / "actions/scripts/open_project.js").read_text(encoding="utf-8")
STATS_JS = (ROOT / "scratch/pcb_stats_v4b.js").read_text(encoding="utf-8")

q = json.loads((ROOT / "data/oshwhub/overnight_failed_queue.json").read_text(encoding="utf-8"))
tests = [x for x in q if "尚未登录" in str(x.get("err", ""))][:3]

for item in tests:
    u = item["uuid"]
    t0 = time.time()
    r1 = executor.invoke(SID, OPEN_JS, {"project_uuid": u}, timeout_ms=90000)
    time.sleep(3)
    r2 = executor.invoke(SID, STATS_JS, None, timeout_ms=120000)
    v = r2.get("value") or {}
    st = v.get("stats") or {}
    nt = v.get("net") or {}
    print(json.dumps({
        "name": item.get("name"), "uuid": u,
        "open_ok": r1.get("ok"), "open_err": str(r1.get("error") or "")[:100],
        "stats_ok": r2.get("ok"), "stage": v.get("stage"),
        "tracks": st.get("tracks"), "vias": st.get("vias"), "layers": st.get("copper_layers"),
        "sch_comp": nt.get("components") or st.get("sch_components"),
        "err_pcb": str(v.get("err_pcb") or v.get("err_sch") or r2.get("error") or "")[:120],
        "sec": round(time.time() - t0, 1),
    }, ensure_ascii=False), flush=True)

# 恢复原 PCB2 激活
back = executor.invoke(SID, "try { await eda.dmt_EditorControl.activateDocument('5be1cfaad4a014bb'); } catch(e) {} return 1;", timeout_ms=20000)
print("restored PCB2 active:", back.get("ok"))
