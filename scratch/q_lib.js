// 在 EDA 综合库里模糊搜索器件，过滤掉社区伪编号（C99 开头）和空编号。
// 用法：invoke --code-file scratch/q_lib.js --args '{"kw":"70k 0603"}' --timeout 60000
const kw = (__CLI__ && __CLI__.args && __CLI__.args.kw) || "10k";
const raw = await eda.lib_Device.search(kw, undefined, undefined, undefined, 40, 1);
const all = raw || [];
const real = all.filter(x => x && x.supplierId && !String(x.supplierId).startsWith("C99") && /^C\d+$/.test(String(x.supplierId)));
return {
  kw,
  rawTotal: all.length,
  realTotal: real.length,
  items: real.slice(0, 15).map(x => ({
    lcsc: x.supplierId,
    name: x.name,
    desc: x.description || "",
    footprint: x.footprint && (x.footprint.name || x.footprint),
  })),
  dropped: all.filter(x => !real.includes(x)).slice(0, 3).map(x => x && x.supplierId),
};
