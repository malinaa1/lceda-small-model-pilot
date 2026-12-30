import json, sys
sys.path.insert(0, ".")
from actions import executor
SID="1948124a-1ebc-432a-8210-5fd6c73256fe"
code = r'''
var pours = eda.pcb_PrimitivePour.getAll();
var arr = Array.isArray(pours) ? pours : (pours && pours.data) || [];
var out = {type: typeof pours, isArr: Array.isArray(pours), n: arr.length, items: []};
for (var i = 0; i < arr.length; i++) {
  var p = arr[i];
  var proto = Object.getPrototypeOf(p);
  var all = [];
  while (proto && proto !== Object.prototype) {
    all = all.concat(Object.getOwnPropertyNames(proto));
    proto = Object.getPrototypeOf(proto);
  }
  out.items.push({i: i, names: all.sort()});
}
return JSON.stringify(out, null, 1);
'''
r = executor.invoke(SID, code, {}, 30000)
print(r.get("value") or r.get("error"))
