var s = await eda.lib_Footprint.getDocumentSource("fa5603d882219520","86a0659a9e4d44cca9e0c584dc86041e");
var o = { type: typeof s, len: s.length, seg1: s.slice(0,60), idx: s.indexOf("||") };
var segs = s.split("||");
o.nseg = segs.length;
o.s3 = segs.length > 2 ? segs[2].slice(0,80) : "";
return JSON.stringify(o);
