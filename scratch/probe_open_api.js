(function(){
  var out = {};
  try { out.edaKeys = Object.keys(window.eda || {}).filter(function(k){return /proj|doc|open/i.test(k)}); } catch(e){ out.e1 = ''+e; }
  try {
    var p = window.eda && window.eda.dmt_Project;
    out.projMethods = p ? Object.keys(p).concat(Object.getOwnPropertyNames(Object.getPrototypeOf(p)||{})).filter(function(k,i,a){return a.indexOf(k)===i && /open|list|load/i.test(k)}) : null;
  } catch(e){ out.e2 = ''+e; }
  return JSON.stringify(out).slice(0,900);
})()
