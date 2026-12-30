// 飞线(未连通)权威统计：getRatlines 是分页的 {items, hasMore, nextCursor, total}
// 用法: runjs.py <SID> pcb\ratlines.js
const all = [];
let cursor = null;
let total = null;
let guard = 0;
do {
  const r = cursor
    ? await eda.pcb_Document.getRatlines({ cursor })
    : await eda.pcb_Document.getRatlines();
  if (!r) break;
  if (typeof r.total === "number") total = r.total;
  const items = r.items || [];
  for (const it of items) all.push(it);
  cursor = r.hasMore ? r.nextCursor : null;
  guard += 1;
  if (guard > 200) break;
} while (cursor);

const byNet = {};
let zeroLen = 0;
let real = 0;
for (const it of all) {
  const n = it.net || "?";
  byNet[n] = (byNet[n] || 0) + 1;
  if (!it.length || it.length === 0) zeroLen += 1;
  else real += 1;
}

// 真正有物理距离的飞线（长度>0）才算未布通
const realItems = all
  .filter((it) => it.length && it.length > 0)
  .map((it) => ({
    net: it.net,
    len: Math.round(it.length * 100) / 100,
    start: it.start,
    end: it.end,
  }));

return {
  totalFromApi: total,
  fetched: all.length,
  zeroLen,
  realCount: real,
  byNet,
  realItems: realItems.slice(0, 40),
};
