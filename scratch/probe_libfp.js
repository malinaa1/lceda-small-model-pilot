var out = {};
out.props = Object.getOwnPropertyNames(eda.lib_Footprint).join(" | ");
out.proto = Object.getOwnPropertyNames(Object.getPrototypeOf(eda.lib_Footprint)).join(" | ");
return JSON.stringify(out);
