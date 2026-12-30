import base64, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from actions import executor

sid = sys.argv[1]
out = Path(sys.argv[2])
code = (ROOT / "scratch" / "export_pcb_pdf.js").read_text(encoding="utf-8")
r = executor.invoke(sid, code, {}, 300000)
v = r.get("value") or {}
print(json.dumps({k: val for k, val in v.items() if k != "b64"}, ensure_ascii=False)[:300])
if v.get("kind") != "bytes":
    raise SystemExit(1)
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(base64.b64decode(v["b64"]))
print("saved", out, out.stat().st_size, "bytes")
