const s = JSON.stringify(await eda.dmt_Project.getCurrentProjectInfo());
const o = JSON.parse(s||"{}");
const out = {keys: Object.keys(o), arrays: {}, items: []};
for(const k of Object.keys(o)){
  const v = o[k];
  if(Array.isArray(v)){ out.arrays[k] = {n: v.length, sample: v[0]? Object.keys(v[0]).slice(0,14): []};
    for(const it of v.slice(0,20)) if(it&&typeof it==="object") out.items.push([k, it.itemType||it.type||"?", it.friendlyName||it.name||"?", (it.uuid||"").slice(0,8)]);
  }
}
return out;
