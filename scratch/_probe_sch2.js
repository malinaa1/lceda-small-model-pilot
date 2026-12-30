const j=(o)=>JSON.parse(JSON.stringify(o||"{}"));
const info=j(await eda.dmt_Project.getCurrentProjectInfo());
const b=(info.data||[]).find(x=>x.schematic)||{};
const pages=(b.schematic&&b.schematic.page)||[];
const out={pages:pages.map(p=>p.name), opened:[], comps:null, nets:null, err:null};
for(const p of pages){
  try{ const t=await eda.dmt_EditorControl.openDocument(p.uuid); if(t){ await eda.dmt_EditorControl.activateDocument(t); await eda.dmt_EditorControl.waitForDocumentReady(t,6000); out.opened.push(p.name); } }catch(e){ out.err=String(e).slice(0,60); }
}
try{ const nl=j(await eda.sch_Netlist.getNetlist()); const c=nl.components||{}; out.comps=Object.keys(c).length; const nt=nl.nets||nl.netlist||null; out.nets=nt?(Array.isArray(nt)?nt.length:Object.keys(nt).length):null; out.ver=nl.version; out.bytes=JSON.stringify(nl).length; }catch(e){ out.err2=String(e).slice(0,80); }
return out;
