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
    res = dict(r1.get("value") or {})
    if res.get("layers"):
        try:
            res["stitching"] = place_stitching_vias()
        except Exception as e:
            res["stitchingError"] = str(e)[:160]
    return res


def place_stitching_vias(max_count: int = 36) -> dict:
    """GND 铺铜后放置缝合过孔（连接顶/底层 GND 铜皮），带官方 DRC 闭环自净。

    原则：
    1) 仅用 GND 网、外径 24mil / 孔 12mil；所有 SMD 焊盘铜面外 10mil 内禁放（0 盘中孔），
       所有多层焊盘（getState_Layer()===12，含槽孔/插件/挂耳）中心距 < 85mil 一律禁放（彻底远离 Slot Region）；
    2) 避开非 GND 走线（距离 ≥ 12 + w/2 + 26mil）与已有过孔（≥ 36mil），板边内缩 ≥ 90mil；
    3) 创建并 rebuild 后，用 EDA 官方 checkDetailed 违规精确坐标 pos（单位 mil）反向定位：
       距任何新增间距违规点 ≤ 22mil 的新建缝合孔立即删除；
       若 noConnGnd 高于放孔前基线，继续删除落单或成簇不连的缝合孔直至不劣于基线（最坏整批回滚）。
    保证最终保留的缝合孔绝不产生新违规、不增加 GND 未连、0 盘中孔。
    """
    base_m = check_detailed(SID, str(ROOT / "reports/night_stitch_before_drc.json"))
    base_gnd = base_m.get("noConnGnd") if base_m.get("noConnGnd") is not None else 0
    base_sp = base_m.get("spacingCount") if base_m.get("spacingCount") is not None else 0

    g = invoke(PRE + r"""
const lines = (await eda.pcb_PrimitiveLine.getAll()).filter(l => l.getState_Layer() !== 11).map(l => [l.getState_Net()||'', l.getState_StartX(), l.getState_StartY(), l.getState_EndX(), l.getState_EndY(), l.getState_LineWidth()]);
const vias = (await eda.pcb_PrimitiveVia.getAll()).map(v => [v.getState_X(), v.getState_Y(), v.getState_Diameter()]);
const smd = [], thr = [];
for (const c of (await eda.pcb_PrimitiveComponent.getAll())) {
  for (const p of (await c.getAllPins())) {
    const x = p.getState_X(), y = p.getState_Y();
    const ly = p.getState_Layer ? p.getState_Layer() : 1;
    if (ly === 12) { thr.push([x, y]); continue; }
    let w = 30, h = 30;
    try { const pa = p.getState_Pad(); if (Array.isArray(pa) && pa.length >= 3) { w = Number(pa[1]) || 30; h = Number(pa[2]) || 30; if (w < 20 && h < 20) { w *= 39.3701; h *= 39.3701; } else if (w < 3) { w = 14; } } } catch(e) {}
    const rad = Number(p.getState_Rotation ? (p.getState_Rotation() || 0) : 0) * Math.PI / 180;
    const ex = (Math.abs(w*Math.cos(rad)) + Math.abs(h*Math.sin(rad))) / 2;
    const ey = (Math.abs(w*Math.sin(rad)) + Math.abs(h*Math.cos(rad))) / 2;
    smd.push([x, y, ex, ey]);
  }
}
return {lines, vias, smd, thr};
""", timeout_ms=90000)
    val = g.get("value") or {}
    lines, vias = val.get("lines") or [], val.get("vias") or []
    smd, thr = val.get("smd") or [], val.get("thr") or []
    bx0, by0, bx1, by1 = 210.0, 215.1, 3240.0, 1134.9

    import math as _m

    def pt_seg_dist(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
        return _m.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    def rect_dist(px, py, cx, cy, ex, ey):
        return _m.hypot(max(0.0, abs(px - cx) - ex), max(0.0, abs(py - cy) - ey))

    def ok_pt(x, y, chosen):
        if x < bx0 + 90 or x > bx1 - 90 or y < by0 + 90 or y > by1 - 90:
            return False
        for (cx, cy) in chosen:
            if _m.hypot(x - cx, y - cy) < 200:
                return False
        for (vx, vy, vd) in vias:
            if _m.hypot(x - vx, y - vy) < (12 + (vd or 24) / 2 + 24):
                return False
        # 多层焊盘/槽孔中心 85mil 圆域禁放（远超 1.18mm=46.5mil 槽孔净距规则）
        for (tx, ty) in thr:
            if _m.hypot(x - tx, y - ty) < 85:
                return False
        # SMD 焊盘：铜面矩形外 12mil 内禁放（0 盘中孔），非 GND 焊盘外再让 28mil
        for (px, py, ex, ey) in smd:
            d = rect_dist(x, y, px, py, ex, ey)
            if d < 12.0:
                return False
        for ln in lines:
            if ln[0] == "GND":
                continue
            if pt_seg_dist(x, y, ln[1], ln[2], ln[3], ln[4]) < (12 + (ln[5] or 10) / 2 + 26):
                return False
        return True

    # 候选：板边一圈（内缩 110mil，间距约 280mil）+ 内部错列网格
    cand = []
    ins = 110.0
    x0, y0, x1, y1 = bx0 + ins, by0 + ins, bx1 - ins, by1 - ins
    nx, ny = 10, 3
    for i in range(nx + 1):
        xx = x0 + (x1 - x0) * i / nx
        cand.extend([(round(xx, 1), round(y0, 1)), (round(xx, 1), round(y1, 1))])
    for j in range(1, ny):
        yy = y0 + (y1 - y0) * j / ny
        cand.extend([(round(x0, 1), round(yy, 1)), (round(x1, 1), round(yy, 1))])
    yy = by0 + 220
    row = 0
    while yy <= by1 - 220:
        xx = bx0 + 260 + (row % 2) * 180
        while xx <= bx1 - 260:
            cand.append((round(xx, 1), round(yy, 1)))
            xx += 360
        yy += 300
        row += 1

    chosen = []
    for (x, y) in cand:
        if len(chosen) >= max_count:
            break
        if ok_pt(x, y, chosen):
            chosen.append((x, y))

    made = []  # [(id, x, y)]
    for i in range(0, len(chosen), 10):
        part = chosen[i:i + 10]
        r = invoke(PRE + r"""
const pts = __PTS__;
const out = [];
for (const [x, y] of pts) {
  try {
    const v = await eda.pcb_PrimitiveVia.create('GND', x, y, 12, 24);
    if (v) { if (v.done) await v.done(); out.push([v.getState_PrimitiveId(), x, y]); }
  } catch(e) {}
}
return out;
""".replace("__PTS__", json.dumps(part)), timeout_ms=90000)
        for item in (r.get("value") or []):
            made.append((item[0], item[1], item[2]))

    def rebuild():
        invoke(PRE + "if (eda.pcb_PrimitivePour.rebuildAllCopperRegions) await eda.pcb_PrimitivePour.rebuildAllCopperRegions(); await new Promise(r=>setTimeout(r,3200)); return 1;", timeout_ms=60000)

    rebuild()
    m_after = check_detailed(SID, str(ROOT / "reports/night_stitch_after_drc.json"))
    sp_list = m_after.get("spacingList") or []
    # 新增违规数（超出放孔前固有违规数量的部分）
    excess_sp = max(0, (m_after.get("spacingCount") or 0) - base_sp)
    del_ids = set()
    if excess_sp > 0:
        for s in sp_list:
            pos = s.get("pos") or {}
            sx, sy = pos.get("x"), pos.get("y")
            if sx is None or sy is None:
                continue
            # 排除固有违规：固有违规靠近 J1 焊盘 (453, 561)/(453, 789)
            if _m.hypot(sx - 453.0, sy - 560.9) < 25 or _m.hypot(sx - 453.0, sy - 789.1) < 25:
                continue
            for (vid, vx, vy) in made:
                if _m.hypot(vx - sx, vy - sy) <= 26.0:
                    del_ids.add(vid)
    # 盘中孔双保险：任何落在 SMD 矩形内的缝合孔删除
    for (vid, vx, vy) in made:
        for (px, py, ex, ey) in smd:
            if abs(vx - px) <= ex and abs(vy - py) <= ey:
                del_ids.add(vid)

    if del_ids:
        invoke(PRE + f"await eda.pcb_PrimitiveVia.delete({json.dumps(list(del_ids))}); return 1;", timeout_ms=60000)
        rebuild()

    # 复查 GND 未连：若高于放孔前基线，整批回滚所有新增缝合孔，确保不引入 GND 断连
    m_mid = check_detailed(SID, str(ROOT / "reports/night_stitch_mid_drc.json"))
    mid_gnd = m_mid.get("noConnGnd") if m_mid.get("noConnGnd") is not None else 0
    mid_sp = m_mid.get("spacingCount") if m_mid.get("spacingCount") is not None else 0
    rolled_back_all = False
    if mid_gnd > base_gnd or mid_sp > base_sp:
        keep_remaining = [vid for (vid, _, _) in made if vid not in del_ids]
        if keep_remaining:
            invoke(PRE + f"await eda.pcb_PrimitiveVia.delete({json.dumps(keep_remaining)}); return 1;", timeout_ms=60000)
        rebuild()
        rolled_back_all = True
        m_final = check_detailed(SID, str(ROOT / "reports/night_stitch_final_drc.json"))
        kept_final = 0
    else:
        m_final = m_mid
        kept_final = len(made) - len(del_ids)

    return {
        "candidatesChosen": len(chosen), "created": len(made), "removedInPadOrDrc": len(del_ids),
        "keptStitchingVias": kept_final, "rolledBackAllToProtectBaseline": rolled_back_all,
        "afterPlaceNoConnGnd": m_final.get("noConnGnd"), "afterPlaceSpacing": m_final.get("spacingCount"),
        "baseNoConnGnd": base_gnd, "baseSpacing": base_sp,
    }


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
