"""查两个浮空图元（$1N712 / $1N713）的真实类型与位置。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

SID = "0a0b8064-6aae-4bf9-a969-653627350b05"
IDS = ["d790866904757b3c", "7bf69123a90ab7fd"]

CODE = """
const ids = %s;
const out = [];
for (const id of ids) {
  const rec = {id};
  try {
    const t = await eda.sch_Primitive.getPrimitiveTypeByPrimitiveId(id);
    rec.type = t && (t.ok !== undefined ? t.value : t);
  } catch (e) { rec.typeErr = String((e && e.message) || e).slice(0, 120); }
  try {
    const b = await eda.sch_Primitive.getPrimitivesBBox([id]);
    rec.bbox = b && (b.ok !== undefined ? b.value : b);
  } catch (e) { rec.bboxErr = String((e && e.message) || e).slice(0, 120); }
  try {
    const p = await eda.sch_Primitive.getPrimitiveByPrimitiveId(id);
    rec.prim = JSON.stringify(p && (p.ok !== undefined ? p.value : p)).slice(0, 400);
  } catch (e) { rec.primErr = String((e && e.message) || e).slice(0, 120); }
  out.push(rec);
}
return out;
""" % json.dumps(IDS)

r = executor.invoke(SID, CODE, timeout_ms=120000)
print(json.dumps(r.get("value") if r.get("ok") else r, ensure_ascii=False, indent=1)[:3000])
