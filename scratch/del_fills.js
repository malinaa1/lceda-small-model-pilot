var fills = await eda.pcb_PrimitiveFill.getAll();
var info = (fills || []).map(function(f){ return {layer: f.getState_Layer(), net: f.getState_Net()}; });
if (fills && fills.length) await eda.pcb_PrimitiveFill.delete(fills.map(function(f){return f.getState_PrimitiveId();}));
await eda.pcb_Document.save();
var after = await eda.pcb_PrimitiveFill.getAll();
return JSON.stringify({before: info, afterCount: after ? after.length : -1});
