const r = await eda.pcb_Document.getRatlines();
const out = { type: typeof r, isArray: Array.isArray(r) };
try {
  out.json = JSON.stringify(r).slice(0, 500);
} catch (e) {
  out.json = "ERR";
}
if (r && typeof r === "object") out.keys = Object.keys(r).slice(0, 20);
if (Array.isArray(r)) out.len = r.length;
return out;
