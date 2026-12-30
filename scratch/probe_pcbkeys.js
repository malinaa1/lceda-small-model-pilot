const keys = Object.keys(eda).filter(k => k.startsWith("pcb_"));
return JSON.stringify(keys);
