var out = {};
var K = Object.keys(eda);
out.groups = K.filter(function(k){ return /Pcb|Project|Pour|Via|Component|Pad|Drill/i.test(k); });
var p = eda.pcb_PrimitivePour;
out.pourApi = p ? Object.getOwnPropertyNames(p).filter(function(k){return k!=='length'&&k!=='name'&&k!=='prototype';}).slice(0,20) : null;
var d = eda.dmt_Project;
out.projApi = d ? Object.getOwnPropertyNames(Object.getPrototypeOf(d)).filter(function(k){return /open|get|current|list/i.test(k);}).slice(0,25) : null;
return JSON.stringify(out);
