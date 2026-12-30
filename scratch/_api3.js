const E=eda; const out={};
for(const n of ["pcb_Layer","pcb_PrimitiveLine","pcb_PrimitivePad","sch_Netlist","sch_Net","sch_Drc","pcb_Document","sch_Document","pcb_PrimitivePour","pcb_PrimitiveVia"]){
  try{ const m=E[n]; let p=Object.getPrototypeOf(m); let names=[];
    while(p&&names.length<40){ names=names.concat(Object.getOwnPropertyNames(p).filter(k=>k!=="constructor"&&!names.includes(k))); p=Object.getPrototypeOf(p); if(!p||p===Object.prototype)break; }
    out[n]=names; }catch(e){ out[n]="ERR:"+String(e).slice(0,30); }
}
return out;
