var ps = await eda.pcb_PrimitivePour.getAll();
var out = {n: ps.length, st: [], rebuild: []};
for (var i=0;i<ps.length;i++){
  out.st.push(JSON.stringify(ps[i]));
}
var p = ps[0];
var reg = await p.getCopperRegion();
out.regType = reg ? String(typeof reg) : "null";
out.regKeys = reg ? Object.keys(reg).join(",") : "";
try { var r2 = await p.rebuildCopperRegion(); out.rebuild.push(JSON.stringify(r2).slice(0,200)); } catch(e){ out.rebuild.push("ERR:"+e.message.slice(0,150)); }
return JSON.stringify(out).slice(0, 1500);
