let items = [], cursor = null, total = null, guard = 0;
do {
  const r = await eda.pcb_Document.getRatlines(cursor ? { cursor } : {});
  total = r.total;
  items = items.concat(r.items || []);
  cursor = r.hasMore ? r.nextCursor : null;
  guard++;
} while (cursor && guard < 60);
return { total, got: items.length, sample: items.slice(0, 5) };
