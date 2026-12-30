try { await eda.pcb_Document.zoomToBoardOutline(); } catch (e) { return { err: String(e).slice(0, 150) }; }
return { zoomed: true };
