const info = await eda.dmt_Project.getCurrentProjectInfo();
const out = {top: Object.keys(info||{}).slice(0,30), docs: []};
const walk = (o) => { if(!o||typeof o!=="object") return;
  if(typeof o.uuid==="string" && (o.name||o.title)) out.docs.push([o.uuid.slice(0,8), o.name||o.title, o.type||o.docType||o.documentType||"?", (o.children? ("kids:"+o.children.length):"")]);
  for(const k of Object.keys(o)){ const v=o[k]; if(v&&typeof v==="object"&&out.docs.length<40) walk(v); } };
walk(info);
out.projectId = info&&(info.projectId||info.uuid);
return out;
