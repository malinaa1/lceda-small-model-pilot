const a = __CLI__.args || {};
const force = typeof a.force === "boolean" ? a.force : true;
const uuid = a.schematic_uuid;

const ok = await eda.pcb_Document.importChanges(uuid, force);
return { imported: Boolean(ok), force, uuid: uuid || null };
