function listm(o){ try { return Object.getOwnPropertyNames(o).filter(k=>{try{return typeof o[k]==="function"}catch(e){return false}}); } catch(e){ return ["<err>"]; } }
const out={};
for (const k of ["pcb_Drc","pcb_Document","pcb_Net","pcb_Ratsnest","pcb_Netlist"]) {
  try { out[k] = eda[k] ? listm(eda[k]) : "undefined"; } catch(e){ out[k]="err:"+e; }
}
return out;
