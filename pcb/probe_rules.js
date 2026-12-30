const rules = await eda.pcb_Drc.getCurrentRuleConfiguration();
const nc = await eda.pcb_Drc.getAllNetClasses();
return { rules, nc };
