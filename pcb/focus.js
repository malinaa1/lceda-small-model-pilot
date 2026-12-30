const a = __CLI__.args || {};
const cx = Number(a.cx === undefined ? 2050 : a.cx);
const cy = Number(a.cy === undefined ? -1450 : a.cy);
await eda.pcb_Document.zoomToBoardOutline();
await eda.pcb_Document.navigateToCoordinates(cx, cy);
return { done: true, cx, cy };
