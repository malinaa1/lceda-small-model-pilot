const info = await eda.dmt_Project.getCurrentProjectInfo();
const s = JSON.stringify(info);
return {len: s? s.length : 0, head: (s||"").slice(0,1200)};
