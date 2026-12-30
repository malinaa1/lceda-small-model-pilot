const f = await eda.pcb_ManufactureData.getPdfFile({ fileName: "pcb.pdf" });
if (!f) return { kind: "undefined" };
const buf = await f.arrayBuffer();
const bytes = new Uint8Array(buf);
let bin = "";
const CH = 8192;
for (let i = 0; i < bytes.length; i += CH) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
return { kind: "bytes", name: f.name, size: bytes.length, b64: btoa(bin) };
