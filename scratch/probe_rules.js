const cfg = await eda.pcb_Drc.getCurrentRuleConfiguration();
const out = { keys: Object.keys(cfg || {}) };
try { out.raw = JSON.parse(JSON.stringify(cfg)); } catch (e) { out.raw = String(cfg); }
return out;
