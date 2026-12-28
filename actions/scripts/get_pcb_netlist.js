const nets = await eda.pcb_Net.getAllNets();
const names = await eda.pcb_Net.getAllNetsName();
return {
  netCount: (nets || []).length,
  nets: (nets || []).map((n) => ({
    net: n.net,
    length: n.length,
    color: n.color,
  })),
  names: names || [],
};
