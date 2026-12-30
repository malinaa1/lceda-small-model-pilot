const E=eda; const out={};
const ks=(m)=>m?Object.keys(m):"null";
for(const n of ["pcb_Layer","pcb_PrimitiveLine","pcb_PrimitivePad","pcb_PrimitiveComponent","sch_Netlist","sch_Net","sch_Drc","pcb_Document","sch_Document","pcb_PrimitivePour"]){
  try{ out[n]=ks(E[n]); }catch(e){ out[n]="ERR:"+String(e).slice(0,30); }
}
return out;
