const r = {};
try { r.nav = await eda.pcb_Document.navigateToCoordinates(1950, -900); } catch (e) { r.navErr = String(e).slice(0, 150); }
try { r.region = await eda.pcb_Document.navigateToRegion({ minX: 0, minY: -1800, maxX: 3900, maxY: 0 }); } catch (e) { r.regionErr = String(e).slice(0, 150); }
return r;
