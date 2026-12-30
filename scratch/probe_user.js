const e = eda.sys_Environment || eda.SYS_Environment; let out={}; try{ out.user = eda.sys_Environment.getUserInfo(); }catch(err){ out.err=String(err); } return JSON.stringify(out).slice(0,800);
