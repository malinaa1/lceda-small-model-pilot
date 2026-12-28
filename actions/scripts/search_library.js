const a = __CLI__.args || {};
const query = a.query;
const limit = Number(a.limit || 10);

if (!query) throw new Error("search_library 需要 query");

const results = await eda.lib_Device.search(query, undefined, undefined, undefined, limit, 1);
return {
  count: (results || []).length,
  items: (results || []).map((r) => ({
    uuid: r.uuid,
    name: r.name,
    supplierId: r.supplierId,
    supplierPart: r.otherProperty?.["Supplier Part"],
    packageName: r.packageName,
  })),
};
