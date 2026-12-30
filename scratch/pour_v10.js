// v10 铺铜：GND 双层实心铜，按板框同尺寸（内缩 25mil），solid + 不保留孤岛。
// 用户口径：只包 GND 的焊盘（异网焊盘由规则间距自动避让），不要十字辐条/桥式。
const pours = await eda.pcb_PrimitivePour.getAll();
if (pours.length) await eda.pcb_PrimitivePour.delete(pours.map(function(p){return p.getState_PrimitiveId();}));
const fills = await eda.pcb_PrimitivePoured.getAll();
if (fills.length) await eda.pcb_PrimitivePoured.delete(fills.map(function(f){return f.getState_PrimitiveId();}));
// 板框 171.4 / -146.5 / 3290.4 / 1496.5 -> 内缩 25 => x 196.4..3265.4, y -121.5..1471.5
// createPolygon 的 R 是"顶边起点 + 朝 -Y 生长"，所以 y 传顶边 1471.5，高 1593。
const polySpec = ['R', 196.4, 1471.5, 3069, 1593, 0, 0];
for (const pair of [[1, 'GND_TOP'], [2, 'GND_BOT']]) {
  const poly = eda.pcb_MathPolygon.createPolygon(polySpec);
  const p = await eda.pcb_PrimitivePour.create('GND', pair[0], poly, 'solid', false, pair[1], 0, 0.2);
  await p.rebuildCopperRegion();
}
await eda.pcb_Document.save();
var all = await eda.pcb_PrimitivePour.getAll();
var res = [];
for (var i = 0; i < all.length; i++) {
  var reg = await all[i].getCopperRegion();
  var f = reg ? await reg.getState_PourFills() : null;
  res.push({layer: all[i].getState_Layer(), fills: Array.isArray(f) ? f.length : -1});
}
var pds = await eda.pcb_PrimitivePoured.getAll();
return JSON.stringify({pours: res, pouredCount: pds.length});
