const nl=JSON.parse(JSON.stringify(await eda.sch_Netlist.getNetlist())||"{}");
const out={keys:Object.keys(nl)};
for(const k of Object.keys(nl)){ const v=nl[k]; out[k]=Array.isArray(v)? ("array:"+v.length+" -> "+JSON.stringify(v[0]||{}).slice(0,160)) : (typeof v==="object"? ("obj:"+Object.keys(v).length+" -> "+JSON.stringify(Object.keys(v).slice(0,5))): (""+v).slice(0,40)); }
return out;
