const vias = await eda.pcb_PrimitiveVia.getAll();
return vias.map((v) => [v.getState_Net(), Math.round(v.getState_X()), Math.round(v.getState_Y()), v.getState_Diameter(), v.getState_HoleDiameter()]);
