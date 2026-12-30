var keys = Object.keys(eda).filter(function(k){ return /rule|drc|design|pour|copper/i.test(k); });
return JSON.stringify(keys.join(" | "));
