var ks = Object.keys(eda).filter(function(k){ return /lib|footprint|Libraries|Document/i.test(k); });
return JSON.stringify({ lib: ks.join(" | ") });
