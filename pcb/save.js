// 保存当前 PCB 文档。教训：不保存的话，文档一重载就回到云端旧版，
// 前面所有布局/布线白做（这轮实测：清铜时报 349 线/39 孔，而刚写完的是 386/35）。
const r = await eda.pcb_Document.save();
return { saved: r === undefined ? true : r };
