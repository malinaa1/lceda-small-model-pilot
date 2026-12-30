const out = {};
function listm(o){ try { return Object.getOwnPropertyNames(o).filter(k=>typeof o[k]==="function"); } catch(e){ return ["<err>"+e]; } }
out.edaKeys = Object.keys(eda).filter(k=>/pcb|net|route|rat/i.test(k));
for (const k of out.edaKeys) { try { out[k] = listm(eda[k]); } catch(e) { out[k]=[]; } }
return out;
