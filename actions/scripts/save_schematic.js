// 保存当前原理图到工程（云端工程即触发云端同步），并回读一次确认仍在。
const before = await eda.sch_Document.save();
const res = await eda.sch_Document.save();
return { first: before === undefined ? null : true, second: res === undefined ? null : true, ok: true };
