import json, sys
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT\scratch")
import batch_dissect as b
from pathlib import Path
b.STATS = Path(r"D:\MOD\LCEDA-PILOT\actions\scripts\pcb_stats_v2.js")
for uid, nm in [("dc91a91e669349898d709a5ba02f5b5f","220V300W"), ("ddcc963f6e234ee5b25bdf62d13c4a6b","USB可编程电源")]:
    r = b.cli(b.OPEN, {"project_uuid": uid})
    if not r.get("ok"):
        print(nm, "open失败", str(r)[:120]); continue
    v = b.cli(b.STATS)
    val = v.get("value") or {}
    st = val.get("stats") or {}
    print(f"{nm}: ok={v.get('ok')} cands={val.get('cands')} tried={val.get('tried')} tracks={st.get('tracks')} vias={st.get('vias')} comps={st.get('components')} 45={st.get('angle_ok_ratio')} pours={st.get('pours')}/{st.get('poured')}")
