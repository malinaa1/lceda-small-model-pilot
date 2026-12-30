const out={};
try{
  const g = (typeof eda!=="undefined")?eda:(typeof pcb!=="undefined"?pcb:null);
  if(g){ out.root = Object.keys(g).filter(k=>/Primitive|Sch|Layer|Doc/i.test(k)).slice(0,80); }
  out.globals = Object.getOwnPropertyNames(globalThis||this).filter(k=>/Primitive|Sch_|pcb_|layer/i.test(k)).slice(0,80);
}catch(e){ out.err=String(e); }
return out;
