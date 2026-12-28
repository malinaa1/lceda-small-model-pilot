const a = __CLI__.args || {};
const type = a.type || "JLCEDA";
const netlist = await eda.sch_Netlist.getNetlist(type);
return { type, netlist };
