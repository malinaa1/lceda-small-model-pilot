import ctypes
import json
import sys
import time
from pathlib import Path
from PIL import ImageGrab

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from actions import executor
from pcb.drc_check import check_detailed, summary_line

sid = "e5d77ea3-5b96-47a3-99b1-09d025a2ea26"
patch = json.loads((ROOT / "runs" / "bottom_bridge_patch.json").read_text(encoding="utf-8"))

# 去重完全相同的线段（同层同起终点或反向同起终点）
seen = set()
segs_dedup = []
for s in patch["segments"]:
    k = (s[0], s[1], round(min(s[2], s[4]), 2), round(min(s[3], s[5]) if s[2] != s[4] else (s[3] + s[5]) / 2, 2), round(max(s[2], s[4]), 2), round(max(s[3], s[5]), 2), s[6])
    # 更严格的正向+反向键
    k1 = (s[0], s[1], round(s[2], 2), round(s[3], 2), round(s[4], 2), round(s[5], 2))
    k2 = (s[0], s[1], round(s[4], 2), round(s[5], 2), round(s[2], 2), round(s[3], 2))
    if k1 in seen or k2 in seen:
        print("drop duplicate seg:", s)
        continue
    seen.add(k1)
    segs_dedup.append(s)

vias_dedup = []
vseen = set()
for v in patch["vias"]:
    vk = (v[0], round(v[2], 2), round(v[3], 2))
    if vk in vseen:
        continue
    vseen.add(vk)
    vias_dedup.append(v)

print(f"incremental apply: {len(segs_dedup)} segs, {len(vias_dedup)} vias")

# 先记录当前已有图元 ID 集合，方便必要时只回滚本次新增
before = executor.invoke(sid, r"""
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
const lids = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Layer() !== 11).map(l => l.getState_PrimitiveId());
const vids = (await eda.pcb_PrimitiveVia.getAll()).map(v => v.getState_PrimitiveId());
return {lids, vids};
""", timeout_ms=30000)["value"]
(ROOT / "runs" / "before_bridge_ids.json").write_text(json.dumps(before), encoding="utf-8")

payload = {"segments": segs_dedup, "vias": vias_dedup}
r = executor.invoke(sid, r"""
const p = %s;
const createdLines = [], failedLines = [];
for (const s of p.segments) {
  const [net, layer, x1, y1, x2, y2, w] = s;
  try {
    const line = await eda.pcb_PrimitiveLine.create(net, Number(layer), Number(x1), Number(y1), Number(x2), Number(y2), Number(w), false);
    await line.done();
    createdLines.push(line.getState_PrimitiveId());
  } catch (e) {
    failedLines.push({s, err: String(e).slice(0, 100)});
  }
}
const createdVias = [], failedVias = [];
for (const v of p.vias) {
  try {
    const via = await eda.pcb_PrimitiveVia.create(v[0], Number(v[2]), Number(v[3]), 12, 24);
    if (via.done) await via.done();
    createdVias.push(via.getState_PrimitiveId());
  } catch (e) {
    failedVias.push({v, err: String(e).slice(0, 100)});
  }
}
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 3500));
return {createdLineCount: createdLines.length, failedLines, createdVias, failedVias};
""" % json.dumps(payload), timeout_ms=180000)
print("EDA apply result:", json.dumps(r.get("value"), ensure_ascii=False))

m = check_detailed(sid, ROOT / "reports" / "trackB_bridge5_drc.json")
print("DRC after bridge5:", summary_line(m))
for v in (m.get("spacingList") or []):
    print("  viol:", v.get("errType"), v.get("obj1"), v.get("obj2", ""), v.get("clearance"))

executor.invoke(sid, r"""
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await eda.pcb_Document.zoomToBoardOutline();
try { await eda.pcb_Document.save(); } catch(e) {}
return 'ok';
""", timeout_ms=30000)
time.sleep(1.5)
ctypes.windll.user32.SetProcessDPIAware()
u = ctypes.windll.user32
hs = []
@ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
def cb(h, l):
    if u.IsWindowVisible(h):
        n = u.GetWindowTextLengthW(h)
        if n > 0:
            b = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, b, n + 1)
            if "嘉立创EDA(专业版)" in b.value:
                hs.append(h)
    return True
u.EnumWindows(cb, 0)
if hs:
    u.SetForegroundWindow(hs[0])
    time.sleep(0.8)
p_shot = ROOT / "reports" / "screenshots" / "trackB_bridge5_check.png"
ImageGrab.grab().save(p_shot)
print("screenshot:", p_shot)
