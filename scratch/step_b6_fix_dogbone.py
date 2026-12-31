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

# 步骤 1：删掉 C1_1 盘中孔 12b71903fae5c743，加狗骨孔 (545.4, 635.1) 与短颈 (547.5,675)->(545.4,635.1)
# 同时删掉 J1_A1B12 盘中孔 698bf5ecadc404c1（狗骨候选接下来逐个试）
r1 = executor.invoke(sid, r"""
await eda.pcb_PrimitiveVia.delete(['12b71903fae5c743', '698bf5ecadc404c1']);
await new Promise(r => setTimeout(r, 500));
// C1_1 狗骨过孔
const v1 = await eda.pcb_PrimitiveVia.create('GND', 545.4, 635.1, 12, 24);
if (v1.done) await v1.done();
// C1_1 短颈引线（焊盘中心到狗骨孔）
const l1 = await eda.pcb_PrimitiveLine.create('GND', 1, 547.5, 675, 545.4, 635.1, 16, false);
await l1.done();
await new Promise(r => setTimeout(r, 800));
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 2500));
return {viaId: v1.getState_PrimitiveId(), lineId: l1.getState_PrimitiveId()};
""", timeout_ms=60000)
print("step1 C1_1 dogbone applied:", r1.get("value"), "ok=", r1.get("ok"))

m1 = check_detailed(sid, ROOT / "reports" / "dogbone_step1_drc.json")
print("after C1_1 dogbone DRC:", summary_line(m1))

# 步骤 2：对 J1_A1B12 附近狗骨候选位逐个实测（只放过孔看铺铜是否自然连通 + 无违规）
cands = [(535, 815), (540, 805), (545, 795), (550, 815), (535, 825), (530, 805), (555, 800)]
best_choice = None
tested_log = []

for (cx, cy) in cands:
    rtry = executor.invoke(sid, r"""
const v = await eda.pcb_PrimitiveVia.create('GND', %s, %s, 12, 24);
if (v.done) await v.done();
await new Promise(r => setTimeout(r, 600));
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 2200));
return v.getState_PrimitiveId();
""" % (cx, cy), timeout_ms=45000)
    vid = (rtry.get("value")) if rtry.get("ok") else None
    if not vid:
        print(f"cand ({cx},{cy}) via create failed:", rtry.get("logs"))
        tested_log.append({"xy": [cx, cy], "error": "via_create_failed"})
        continue
    mm = check_detailed(sid, ROOT / "reports" / f"dogbone_try_{cx}_{cy}_drc.json")
    sp = mm.get("spacingList") or []
    gnd_unconn = 0
    non_gnd = 0
    # 从 check_detailed 统计 gnd 未连：m 里怎么存？看 summary_line 源码确认字段，先解析报告 keys
    summary = summary_line(mm)
    rec = {"xy": [cx, cy], "vid": vid, "summary": summary, "violCount": len(sp), "viols": [(x.get("errType"), x.get("obj1"), x.get("obj2"), x.get("clearance")) for x in sp]}
    tested_log.append(rec)
    print(f"cand ({cx},{cy}): {summary}")
    if len(sp) <= 2:
        # 检查是否只剩固有 2 条槽孔间距
        non_inherent = [x for x in sp if not ("Slot" in str(x.get("obj2")) and "J1" in str(x.get("obj1")) and x.get("clearance") and abs(x.get("clearance") - 0.6) < 0.01)]
        # 同时确认 GND 未连为 0（summary 里 "(GND未连 N" 字段）
        import re
        mg = re.search(r"GND未连 (\d+)", summary)
        ngnd = int(mg.group(1)) if mg else 999
        if ngnd == 0 and len(non_inherent) == 0:
            best_choice = rec
            print(">>> FOUND PERFECT J1_A1B12 dogbone (no in-pad, GND unconn=0, only inherent 2 viols):", cx, cy)
            break
    # 不满意则删掉该测试过孔再试下一个
    executor.invoke(sid, f"""
await eda.pcb_PrimitiveVia.delete(['{vid}']);
await new Promise(r => setTimeout(r, 400));
return 1;
""", timeout_ms=30000)

(ROOT / "runs" / "dogbone_fix_result.json").write_text(json.dumps({"best": best_choice, "log": tested_log}, ensure_ascii=False, indent=2), encoding="utf-8")

# 重建并保存文档、缩放全板并截图亲眼验收
executor.invoke(sid, r"""
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 2000));
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId || '5be1cfaad4a014bb');
await eda.pcb_Document.zoomToBoardOutline();
try { await eda.pcb_Document.save(); } catch(e) {}
return 'ok';
""", timeout_ms=45000)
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
p_shot = ROOT / "reports" / "screenshots" / "dogbone_fix_full.png"
ImageGrab.grab().save(p_shot)
print("final screenshot:", p_shot)
