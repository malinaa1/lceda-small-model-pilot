# -*- coding: utf-8 -*-
"""夜间实验专用：PCB2 桌面画布安全操作公共库。
铁律：每次实验结束（含异常）都必须调用 restore_best_board() 恢复用户已验收的最优全连通板。
"""
from __future__ import annotations

import ctypes
import json
import sys
import time
from pathlib import Path

from PIL import ImageGrab

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from pcb.drc_check import check_detailed, summary_line  # noqa: E402

SID = "e5d77ea3-5b96-47a3-99b1-09d025a2ea26"
PCB_UUID = "5be1cfaad4a014bb"
BEST_ARCHIVE = ROOT / "runs" / "trackB_hybrid_all_connected_clean.json"
SHOT_DIR = ROOT / "reports" / "screenshots"

PRE = f"""
try {{ const t = await eda.dmt_EditorControl.openDocument('{PCB_UUID}'); await eda.dmt_EditorControl.activateDocument(t || '{PCB_UUID}'); }} catch(e) {{}}
await new Promise(r => setTimeout(r, 1000));
"""


def invoke(code: str, timeout_ms: int = 120000, args=None):
    return executor.invoke(SID, code, args=args, timeout_ms=timeout_ms) if args is not None else executor.invoke(SID, code, timeout_ms=timeout_ms)


def clear_tracks_and_pours() -> dict:
    r = invoke(PRE + r"""
const lines = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Layer() !== 11).map(l => l.getState_PrimitiveId());
const vias = (await eda.pcb_PrimitiveVia.getAll()).map(v => v.getState_PrimitiveId());
const pours = (await eda.pcb_PrimitivePour.getAll()).map(p => p.getState_PrimitiveId());
if (lines.length) await eda.pcb_PrimitiveLine.delete(lines);
if (vias.length) await eda.pcb_PrimitiveVia.delete(vias);
if (pours.length) await eda.pcb_PrimitivePour.delete(pours);
await new Promise(r => setTimeout(r, 1500));
const remain = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Layer() !== 11).length;
return {deletedLines: lines.length, deletedVias: vias.length, deletedPours: pours.length, remainLines: remain};
""")
    time.sleep(1.5)
    return r.get("value") or {}


def apply_segments(segments: list, vias: list) -> dict:
    js = (ROOT / "pcb" / "apply_route.js").read_text(encoding="utf-8")
    # 转成 apply_route.js 期望的 [[net,layer,x1,y1,x2,y2,w],...] 与 [[net,layer,x,y],...]
    segs = [list(s) if isinstance(s, (list, tuple)) else [s["net"], s["layer"], s["x1"], s["y1"], s["x2"], s["y2"], s.get("w") or 8] for s in segments]
    vlist = [list(v) if isinstance(v, (list, tuple)) else [v["net"], v.get("layer", 1), v["x"], v["y"]] for v in vias]
    tot_l, tot_v, unwritten = 0, 0, list(segs)
    for _pass in range(3):
        if not unwritten:
            break
        nxt = []
        for i in range(0, len(unwritten), 45):
            part = unwritten[i:i + 45]
            r = invoke(js, timeout_ms=150000, args={"segments": part, "vias": []})
            val = r.get("value") or {}
            if r.get("ok") and val:
                tot_l += val.get("created", {}).get("lines", 0)
                nxt.extend(val.get("failedLines") or [])
            else:
                nxt.extend(part)
        unwritten = nxt
        if unwritten:
            time.sleep(2)
    for i in range(0, len(vlist), 40):
        part = vlist[i:i + 40]
        for _try in range(3):
            r = invoke(js, timeout_ms=120000, args={"segments": [], "vias": part})
            val = r.get("value") or {}
            if r.get("ok") and val:
                tot_v += val.get("created", {}).get("vias", 0)
                break
            time.sleep(2)
    time.sleep(2)
    cnt = invoke(PRE + r"""
const ls = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Layer() !== 11).length;
const vs = (await eda.pcb_PrimitiveVia.getAll()).length;
return {lines: ls, vias: vs};
""")
    return {"createdLines": tot_l, "createdVias": tot_v, "unwrittenLines": len(unwritten), "edaCount": cnt.get("value") or {}}


def run_autoroute_full(timeout_s: int = 240) -> dict:
    r = invoke(PRE + r"""
const opt = EPCB_AutoRoutingOptimization.COMPLETION;
const job = await eda.pcb_Document.startAutoRouting({ optimization: opt });
return {jobId: job.jobId};
""", timeout_ms=45000)
    v = r.get("value") or {}
    job_id = v.get("jobId")
    if not job_id:
        return {"ok": False, "err": str(r)[:200]}
    t0 = time.time()
    st = None
    while time.time() - t0 < timeout_s:
        time.sleep(4)
        rs = invoke(f"return await eda.pcb_Document.getAutoJobStatus('{job_id}');", timeout_ms=30000)
        st = rs.get("value")
        s = str(st).lower()
        if "completed" in s or "failed" in s or "cancelled" in s:
            break
    return {"ok": True, "sec": round(time.time() - t0, 1), "status": st}


def pour_gnd_direct() -> dict:
    r1 = invoke(PRE + r"""
const comps = await eda.pcb_PrimitiveComponent.getAll();
let setOk = 0;
for (const c of comps) {
  for (const p of (await c.getAllPins())) {
    if (p.getState_Net() === 'GND') {
      try {
        const ap = p.toAsync ? p.toAsync() : p;
        ap.setState_HeatWelding({connectionMethod: 'Direct-connected'});
        if (ap.done) await ap.done();
        setOk++;
      } catch(e) {}
    }
  }
}
const oldPours = await eda.pcb_PrimitivePour.getAll();
if (oldPours && oldPours.length) {
  await eda.pcb_PrimitivePour.delete(oldPours.map(p => p.getState_PrimitiveId()));
  await new Promise(r => setTimeout(r, 1000));
}
const polylines = await eda.pcb_PrimitivePolyline.getAll();
const outline = polylines.find(p => p.getState_Layer() === 11);
if (!outline) return {gndPads: setOk, err: 'no outline polyline'};
const pg = outline.getState_Polygon();
const made = [];
for (const [layer, name] of [[1, 'GND_TOP'], [2, 'GND_BOT']]) {
  const p = await eda.pcb_PrimitivePour.create('GND', layer, pg, 'solid', false, name, 0, 10, false);
  made.push(layer);
}
if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions();
await new Promise(r => setTimeout(r, 3000));
return {gndPads: setOk, layers: made};
""", timeout_ms=120000)
    return r1.get("value") or {}


def scan_in_pad() -> dict:
    r = invoke(PRE + r"""
const vias = await eda.pcb_PrimitiveVia.getAll();
const rects = [];
for (const c of (await eda.pcb_PrimitiveComponent.getAll())) {
  for (const p of (await c.getAllPins())) {
    const ly = p.getState_Layer ? p.getState_PrimitiveLayer?.() : null;
    let w = 30, h = 30;
    try { const pa = p.getState_Pad(); if (Array.isArray(pa) && pa.length >= 3) { w = Number(pa[1]) || 30; h = Number(pa[2]) || 30; if (Math.max(w, h) < 20) { w *= 39.3701; h *= 39.3701; } } } catch(e) {}
    const rot = Number(p.getState_Rotation ? (p.getState_Rotation() || 0) : 0) % 180;
    const ex = (Math.abs(rot) > 45 ? h : w) / 2 + 2;
    const ey = (Math.abs(rot) > 45 ? w : h) / 2 + 2;
    const x = p.getState_X(), y = p.getState_Y();
    const isThrough = (ly === 12);
    if (!isThrough) rects.push([x - ex, x + ex, y - ey, y + ey]);
  }
}
const inPad = [];
for (const v of vias) {
  const x = v.getState_X(), y = v.getState_Y();
  for (const rr of rects) {
    if (x >= rr[0] && x <= rr[1] && y >= rr[2] && y <= rr[3]) {
      inPad.push({x: Math.round(x*10)/10, y: Math.round(y*10)/10});
      break;
    }
  }
}
return {viaTotal: vias.length, inPadCount: inPad.length, inPadSample: inPad.slice(0, 8)};
""")
    return r.get("value") or {}


def capture(tag: str) -> str:
    try:
        invoke(PRE + r"""
try { await eda.pcb_Document.zoomToBoardOutline(); } catch(e) {}
return 'ok';
""", timeout_ms=30000)
    except Exception:
        pass
    time.sleep(1.5)
    ctypes.windll.user32.SetProcessDPIAware()
    user32 = ctypes.windll.user32
    hwnds = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_cb(hwnd, lparam):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n > 0:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if "嘉立创EDA(专业版)" in buf.value:
                    hwnds.append(hwnd)
        return True

    user32.EnumWindows(enum_cb, 0)
    if hwnds:
        try:
            user32.SetForegroundWindow(hwnds[0])
        except Exception:
            pass
        time.sleep(1.0)
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    p = SHOT_DIR / f"night_{tag}.png"
    ImageGrab.grab().save(p)
    return str(p)


def save_doc():
    try:
        invoke(PRE + "await eda.pcb_Document.save(); return 'saved';", timeout_ms=60000)
    except Exception:
        pass


def evaluate(tag: str, save: bool = False) -> dict:
    drc_path = ROOT / f"reports/night_drc_{tag}.json"
    m = check_detailed(SID, str(drc_path))
    inp = scan_in_pad()
    shot = capture(tag)
    if save:
        save_doc()
    out = {
        "noConnNonGnd": m.get("noConnNonGnd"),
        "noConnGnd": m.get("noConnGnd"),
        "nonGndUnconnByNet": m.get("nonGndUnconnByNet"),
        "spacingCount": m.get("spacingCount"),
        "segCount": m.get("segCount"),
        "viaCount": m.get("viaCount"),
        "totalLenMil": m.get("totalLenMil"),
        "angle45Ratio": m.get("angle45Ratio"),
        "inPadCount": inp.get("inPadCount"),
        "inPadSample": inp.get("inPadSample"),
        "summary": summary_line(m),
        "drcJson": str(drc_path),
        "screenshot": shot,
    }
    return out


def restore_best_board(tag: str = "restore_best") -> dict:
    """把画布恢复成用户已验收的最优全连通干净板（278线/26孔 + GND实心直连铺铜）并保存。"""
    data = json.loads(BEST_ARCHIVE.read_text(encoding="utf-8"))
    last = {}
    for attempt in range(1, 3):
        try:
            clear_tracks_and_pours()
            apply_segments(data["lines"], data["vias"])
            pour_gnd_direct()
            last = evaluate(f"{tag}_{attempt}", save=True)
            last["restoreAttempt"] = attempt
            if last.get("noConnNonGnd") == 0 and last.get("noConnGnd") == 0:
                return last
        except Exception as e:
            last = {"restoreError": str(e)[:200], "restoreAttempt": attempt}
    return last
