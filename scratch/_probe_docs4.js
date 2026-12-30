const o = JSON.parse(JSON.stringify(await eda.dmt_Project.getCurrentProjectInfo())||"{}");
const b = (o.data||[])[0]||{};
return {board_keys: Object.keys(b), pcb: JSON.stringify(b.pcb||null).slice(0,200), sch: JSON.stringify(b.schematic||null).slice(0,200), names: (o.data||[]).map(x=>[x.name, !!(x.pcb), !!(x.schematic)])};
