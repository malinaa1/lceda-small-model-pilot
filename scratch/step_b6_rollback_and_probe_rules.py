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

# 先打印本次 bridge5 DRC 详细违规值（minDistance 单位是 mil 还是 mm 也一并看清）
d_prev = json.loads((ROOT / "reports" / "trackB_bridge5_drc.json").read_text(encoding="utf-8"))
for v in d_prev.get("spacingList", []):
    print("PREV viol:", v.get("errType"), v.get("obj1"), v.get("obj2"), "minDist=", v.get("minDistance"), "clear=", v.get("clearance"), "pos=", v.get("pos"))

r = executor.invoke(sid, r"""
const before = %s;
const beforeL = new Set(before.lids), beforeV = new Set(before.vids);
const toDelL = [];
for (const l of (await eda.pcb_PrimitiveLine.getAll())) {
  if (l.getState_Layer() === 11) continue;
  if (!beforeL.has(l.getState_PrimitiveId())) toDelL.push(l.getState_PrimitiveId());
}
const toDelV = [];
for (const v of (await eda.pcb_PrimitiveVia.getAll())) {
  if (!beforeV.has(v.getState_PrimitiveId())) toDelV.push(v.getState_PrimitiveId());
}
if (toDelL.length) await eda.pcb_PrimitiveLine.delete(toDelL);
if (toDelV.length) await eda.pcb_PrimitiveVia.delete(toDelV);
await new Promise(r => setTimeout(r, 1500));
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 2500));

// 读取 J1 特殊焊盘/槽孔完整信息 & Region 图元 & 规则间距线索
const comps = await eda.pcb_PrimitiveComponent.getAll();
const j1 = comps.find(c => c.getState_Designator() === 'J1');
const j1Special = [];
for (const p of (await j1.getAllPins())) {
  j1Special.push({
    num: p.getState_PadNumber(), net: p.getState_Net(), x: p.getState_X(), y: p.getState_Y(),
    layer: p.getState_Layer(), pad: p.getState_Pad(), rot: p.getState_Rotation(),
    hole: p.getState_Hole(), special: p.getState_SpecialPad ? p.getState_SpecialPad() : null,
  });
}
const regions = [];
try {
  const rs = await eda.pcb_PrimitiveRegion.getAll();
  for (const reg of rs) {
    regions.push({
      layer: reg.getState_Layer(), ruleType: reg.getState_RuleType ? reg.getState_RuleType() : null,
      keys: Object.keys(reg).filter(k => !k.startsWith('_')).slice(0, 30),
      polySrc: (function(){ try { const p = reg.getState_Polygon(); return p && p.getSource ? JSON.stringify(p.getSource()).slice(0, 500) : null; } catch(e){ return String(e); } })()
    });
  }
} catch(e) { regions.push({err: String(e)}); }

const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await eda.pcb_Document.zoomToBoardOutline();
return {deletedL: toDelL.length, deletedV: toDelV.length, j1Special, regions};
""" % json.dumps({"lids": before_lids, "vids": before_vids} if False else {}), timeout_ms=60000) if False else None

before = json.loads((ROOT / "runs" / "before_bridge_ids.json").read_text(encoding="utf-8"))
js = (r"""
const before = %s;
const beforeL = new Set(before.lids), beforeV = new Set(before.vids);
const toDelL = [];
for (const l of (await eda.pcb_PrimitiveLine.getAll())) {
  if (l.getState_Layer() === 11) continue;
  if (!beforeL.has(l.getState_PrimitiveId())) toDelL.push(l.getState_PrimitiveId());
}
const toDelV = [];
for (const v of (await eda.pcb_PrimitiveVia.getAll())) {
  if (!beforeV.has(v.getState_PrimitiveId())) toDelV.push(v.getState_PrimitiveId());
}
if (toDelL.length) await eda.pcb_PrimitiveLine.delete(toDelL);
if (toDelV.length) await eda.pcb_PrimitiveVia.delete(toDelV);
await new Promise(r => setTimeout(r, 1500));
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 2500));

const comps = await eda.pcb_PrimitiveComponent.getAll();
const j1 = comps.find(c => c.getState_Designator() === 'J1');
const j1Special = [];
for (const p of (await j1.getAllPins())) {
  j1Special.push({
    num: p.getState_PadNumber(), net: p.getState_Net(), x: p.getState_X(), y: p.getState_Y(),
    layer: p.getState_Layer(), pad: p.getState_Pad(), rot: p.getState_Rotation(),
    hole: p.getState_Hole(), special: p.getState_SpecialPad ? p.getState_SpecialPad() : null,
  });
}
const regions = [];
try {
  const rs = await eda.pcb_PrimitiveRegion.getAll();
  for (const reg of rs) {
    regions.push({
      layer: reg.getState_Layer(), ruleType: reg.getState_RuleType ? reg.getState_RuleType() : null,
      polySrc: (function(){ try { const p = reg.getState_Polygon(); return p && p.getSource ? JSON.stringify(p.getSource()).slice(0, 600) : null; } catch(e){ return String(e); } })()
    });
  }
} catch(e) { regions.push({err: String(e)}); }

const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await eda.pcb_Document.zoomToBoardOutline();
return {deletedL: toDelL.length, deletedV: toDelV.length, j1Special, regions};
""" % json.dumps(before))

res = executor.invoke(sid, js, timeout_ms=90000)
val = res.get("value") or {}
print("rollback:", val.get("deletedL"), "lines,", val.get("deletedV"), "vias")
print("regions:", json.dumps(val.get("regions"), ensure_ascii=False)[:1500])
for p in (val.get("j1Special") or []):
    if p.get("special") or p.get("hole") or p.get("layer") not in (1, 2) or (isinstance(p.get("pad"), list) and p["pad"][1] < 5):
        print("J1 special pad:", json.dumps(p, ensure_ascii=False))

(ROOT / "runs" / "j1_slots_and_regions.json").write_text(json.dumps({"j1Special": val.get("j1Special"), "regions": val.get("regions")}, ensure_ascii=False, indent=2), encoding="utf-8")

m = check_detailed(sid, ROOT / "reports" / "after_rollback_drc.json")
print("DRC after rollback:", summary_line(m))

time.sleep(1)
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
ImageGrab.grab().save(ROOT / "reports" / "screenshots" / "after_bridge_rollback_check.png")
print("rollback screenshot saved")
