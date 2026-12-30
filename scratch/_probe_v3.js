const E=eda;
const safe=(f)=>{try{return f()}catch(e){return "ERR:"+String(e).slice(0,50)}};
const cnt=(m)=>{const o=safe(()=>m.getAll());return (o&&o.length!==undefined)?o.length:o};
const out={
 layers: safe(()=>E.pcb_Layer.getAll?E.pcb_Layer.getAll().map(l=>({id:l.id||l.layerId||l.layer,name:l.name||l.layerName})).slice(0,40):"none"),
 pcb:{line:cnt(E.pcb_PrimitiveLine),via:cnt(E.pcb_PrimitiveVia),comp:cnt(E.pcb_PrimitiveComponent),pad:cnt(E.pcb_PrimitivePad),region:cnt(E.pcb_PrimitiveRegion),dim:cnt(E.pcb_PrimitiveDimension)},
 sch:{comp:cnt(E.sch_PrimitiveComponent),wire:cnt(E.sch_PrimitiveWire),pin:cnt(E.sch_PrimitivePin),bus:cnt(E.sch_PrimitiveBus),net:cnt(E.sch_Net)},
 netlist: safe(()=>{const m=E.sch_Netlist;const n=m.getAll?m.getAll():(m.get?m.get():null);return n?{n:(n.length||Object.keys(n).length),sample:JSON.stringify(Array.isArray(n)?n[0]:n).slice(0,160)}:"null"}),
 schDrc: safe(()=>{const d=E.sch_Drc;const r=d.getReport?d.getReport():(d.getAll?d.getAll():null);return r?(r.length!==undefined?{n:r.length,s:JSON.stringify(r[0]).slice(0,100)}:JSON.stringify(r).slice(0,120)):"null"})
};
return out;
