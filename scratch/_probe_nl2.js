const raw=await eda.sch_Netlist.getNetlist();
const nl=(typeof raw==="string")?JSON.parse(raw):JSON.parse(JSON.stringify(raw));
const out={keys:Object.keys(nl)};
for(const k of Object.keys(nl)){ const v=nl[k]; out[k]=Array.isArray(v)?("arr "+v.length):(v&&typeof v==="object"?("obj "+Object.keys(v).length):("scalar "+String(v).slice(0,20))); }
return out;
