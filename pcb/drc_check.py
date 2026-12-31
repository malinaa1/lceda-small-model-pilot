"""统一的 EDA 真实 DRC 验收：使用 checkDetailed({strict:true}) 扁平结果 + 图元 ID 反查网络。

禁止再用 pcb_Drc.check() 的面板折叠树去数错误数（存在聚合和重复引用）。
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from actions import executor

_JS = r"""
const tabId = await eda.dmt_EditorControl.openDocument('5be1cfaad4a014bb');
await eda.dmt_EditorControl.activateDocument(tabId);
await new Promise(r => setTimeout(r, 800));

// 1) 建立图元 ID -> {net, kind, label} 映射（含 Pad、Track、Via）
const idMap = {};
for (const c of (await eda.pcb_PrimitiveComponent.getAll()) || []) {
  const des = String(c.getState_Designator());
  for (const p of (await c.getAllPins()) || []) {
    try { idMap[p.getState_PrimitiveId()] = {net: p.getState_Net() || '', kind: 'Pad', label: des + '_' + p.getState_PadNumber()}; } catch(e) {}
  }
}
for (const l of (await eda.pcb_PrimitiveLine.getAll()) || []) {
  if (l.getState_Layer() === 11) continue;
  idMap[l.getState_PrimitiveId()] = {net: l.getState_Net() || '', kind: 'Track', label: 'Track'};
}
for (const v of (await eda.pcb_PrimitiveVia.getAll()) || []) {
  idMap[v.getState_PrimitiveId()] = {net: v.getState_Net() || '', kind: 'Via', label: 'Via'};
}

let drcRes = {};
try {
  drcRes = await eda.pcb_Drc.checkDetailed({strict: true});
} catch (e) { drcRes = {error: String(e), violations: []}; }
const viols = (drcRes && drcRes.violations) || [];

// 2) 画布几何测量
const lines = (await eda.pcb_PrimitiveLine.getAll()) || [];
const segs = [], byNet = {};
let len = 0, a45ok = 0;
for (const l of lines) {
  const ly = l.getState_Layer();
  if (ly === 11) continue;
  const x1 = l.getState_StartX(), y1 = l.getState_StartY(), x2 = l.getState_EndX(), y2 = l.getState_EndY();
  const dx = Math.abs(x2-x1), dy = Math.abs(y2-y1);
  len += Math.hypot(dx, dy);
  if (dx < 0.05 || dy < 0.05 || Math.abs(dx-dy) < 0.1) a45ok++;
  segs.push(1);
  const n = l.getState_Net() || '';
  byNet[n] = (byNet[n] || 0) + 1;
}
const vias = (await eda.pcb_PrimitiveVia.getAll()) || [];

let noConnGnd = 0, noConnNonGnd = 0, noConnUnknown = 0;
const nonGndUnconnByNet = {};
const noConnUnknownSamples = [];
const spacingList = [];
for (const v of viols) {
  const et = v.errorType || '';
  const info1 = idMap[v.obj1] || null;
  const info2 = idMap[v.obj2] || null;
  const net = (info1 && info1.net) || (info2 && info2.net) || '';
  if (et === 'No Connection') {
    if (net === 'GND') noConnGnd++;
    else if (net) { noConnNonGnd++; nonGndUnconnByNet[net] = (nonGndUnconnByNet[net] || 0) + 1; }
    else {
      // 裸 Track 或未知对象：也计入非 GND 未连（因为若是 GND 走线不会只有 GND 报）
      noConnNonGnd++;
      const uk = '(未标网络:' + (info1 ? info1.kind : String(v.obj1Type)) + ')';
      nonGndUnconnByNet[uk] = (nonGndUnconnByNet[uk] || 0) + 1;
      if (noConnUnknownSamples.length < 10) noConnUnknownSamples.push(v);
    }
  } else {
    // 间距类：判明是否同网络 / 封装内部 / 具体对象
    const sameNet = net && info1 && info2 && info1.net === info2.net;
    spacingList.push({
      errType: et,
      rule: v.ruleName || '',
      obj1: (info1 ? info1.label + '(' + info1.net + ')' : v.obj1Type),
      obj2: (info2 ? info2.label + '(' + info2.net + ')' : v.obj2Type),
      net: net,
      pos: v.position,
      minDistance: v.minDistance, clearance: v.clearance,
      sameNet: !!sameNet,
    });
  }
}
return {
  drcState: drcRes && drcRes.state, drcError: (drcRes && drcRes.error) || null,
  totalViolations: viols.length,
  noConnGnd, noConnNonGnd, nonGndUnconnByNet, noConnUnknownSamples,
  spacingCount: spacingList.length, spacingList: spacingList.slice(0, 40),
  segCount: segs.length, viaCount: vias.length,
  totalLenMil: Math.round(len), angle45Ratio: segs.length ? +(a45ok / segs.length).toFixed(4) : 0,
  byNet,
};
"""


def check_detailed(sid: str, save_path: str | Path | None = None) -> dict:
    r = executor.invoke(sid, _JS, timeout_ms=120000)
    if not r.get("ok") or r.get("value") is None:
        return {"error": r.get("error") or "checkDetailed failed"}
    v = r["value"]
    if save_path:
        Path(save_path).write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    return v


def summary_line(m: dict) -> str:
    return (f"段 {m.get('segCount')} 过孔 {m.get('viaCount')} 总长 {m.get('totalLenMil')}mil "
            f"45°比 {m.get('angle45Ratio')} | 非GND未连 {m.get('noConnNonGnd')} "
            f"(GND未连 {m.get('noConnGnd')} 铺铜前预期) | 间距/其它违规 {m.get('spacingCount')}")
