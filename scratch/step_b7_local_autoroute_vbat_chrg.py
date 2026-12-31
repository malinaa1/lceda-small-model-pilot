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

# 先备份当前线/孔/铺铜 ID 供必要时精确回滚
backup = executor.invoke(sid, r"""
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await new Promise(r => setTimeout(r, 800));
const lines = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Layer() !== 11).map(l => l.getState_PrimitiveId());
const vias = (await eda.pcb_PrimitiveVia.getAll()).map(v => v.getState_PrimitiveId());
const pours = (await eda.pcb_PrimitivePour.getAll()).map(p => p.getState_PrimitiveId());
return {lines, vias, pours, enums: {
  opt: Object.fromEntries(Object.entries(EPCB_AutoRoutingOptimization || {}).filter(([k,v]) => typeof v === 'number')),
  exm: Object.fromEntries(Object.entries(EPCB_AutoRoutingExistingPrimitiveMode || {}))
}};
""", timeout_ms=45000)
bv = backup.get("value") or {}
print("backup counts: lines=", len(bv.get("lines", [])), "vias=", len(bv.get("vias", [])), "enums=", bv.get("enums"))
(ROOT / "runs" / "before_local_route_backup_ids.json").write_text(json.dumps(bv), encoding="utf-8")

# 用常规引擎（不传 ULTRA_FAST）+ RoutingNets 只布 VBAT 和 CHRG，保留已有走线
r_start = executor.invoke(sid, r"""
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await new Promise(r => setTimeout(r, 800));
const optEnum = (typeof EPCB_AutoRoutingOptimization !== 'undefined') ? EPCB_AutoRoutingOptimization : null;
const exEnum = (typeof EPCB_AutoRoutingExistingPrimitiveMode !== 'undefined') ? EPCB_AutoRoutingExistingPrimitiveMode : null;
const props = {
  RoutingNets: ['VBAT', 'CHRG'],
  ignoreNets: ['GND'],
  optimization: optEnum ? (optEnum.COMPLETION ?? 0) : 0,
};
if (exEnum) {
  const keepKey = Object.keys(exEnum).find(k => /KEEP|RETAIN|EXIST/i.test(k));
  if (keepKey) props.existingPrimitiveMode = exEnum[keepKey];
}
try {
  const job = await eda.pcb_Document.startAutoRouting(props);
  return {started: true, jobId: job.jobId, props};
} catch (e) {
  return {started: false, err: String(e), props};
}
""", timeout_ms=45000)
print("startAutoRouting:", r_start.get("value"))
sv = r_start.get("value") or {}
if not sv.get("started"):
    sys.exit(1)

job_id = sv["jobId"]
t0 = time.time()
status = None
while time.time() - t0 < 210:
    time.sleep(4)
    rs = executor.invoke(sid, f"return await eda.pcb_Document.getAutoJobStatus('{job_id}');", timeout_ms=30000)
    status = rs.get("value")
    st_str = str(status)
    if "completed" in st_str.lower() or "failed" in st_str.lower() or "cancelled" in st_str.lower():
        break
print(f"job finished in {time.time()-t0:.1f}s, status:", json.dumps(status, ensure_ascii=False)[:600])

# 重建铺铜 + 检查 DRC + 检查盘中孔 + 保存 + 截图
rf = executor.invoke(sid, r"""
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 3000));
// 扫描盘中孔
const vias = await eda.pcb_PrimitiveVia.getAll();
const inPad = [];
for (const c of (await eda.pcb_PrimitiveComponent.getAll())) {
  for (const p of (await c.getAllPins())) {
    const sp = p.getState_Pad();
    if (!sp || sp[1] < 5 || p.getState_Layer() !== 1) continue;
    const a = (p.getState_Rotation() || 0) * Math.PI / 180;
    const w = sp[1], h = sp[2];
    const hx = (Math.abs(w*Math.cos(a)) + Math.abs(h*Math.sin(a))) / 2;
    const hy = (Math.abs(w*Math.sin(a)) + Math.abs(h*Math.cos(a))) / 2;
    for (const v of vias) {
      if (Math.abs(v.getState_X() - p.getState_X()) < hx - 0.5 && Math.abs(v.getState_Y() - p.getState_Y()) < hy - 0.5) {
        inPad.push({viaNet: v.getState_Net(), x: v.getState_X(), y: v.getState_Y(), pad: c.getState_Designator() + '_' + p.getState_PadNumber(), padNet: p.getState_Net(), id: v.getState_PrimitiveId()});
      }
    }
  }
}
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await eda.pcb_Document.zoomToBoardOutline();
try { await eda.pcb_Document.save(); } catch(e) {}
return {inPad, viaCount: vias.length};
""", timeout_ms=60000)
print("post check:", rf.get("value"))

m = check_detailed(sid, ROOT / "reports" / "trackB_after_local_route_drc.json")
print("DRC after local route:", summary_line(m))
print("nonGndUnconnByNet:", m.get("nonGndUnconnByNet"))
for v in (m.get("spacingList") or []):
    print("  viol:", v.get("errType"), v.get("obj1"), v.get("obj2"), "minDist=", v.get("minDistance"), "clear=", v.get("clearance"))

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
p_shot = ROOT / "reports" / "screenshots" / "after_local_route_check.png"
ImageGrab.grab().save(p_shot)
print("screenshot:", p_shot)
