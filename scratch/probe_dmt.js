const o = {};
for (const k of ["dmt_Pcb","dmt_Project","dmt_Folder"]) {
  o[k] = Object.keys(eda[k]).filter(x => typeof eda[k][x] === "function");
}
return JSON.stringify(o);
