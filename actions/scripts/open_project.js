const a = __CLI__.args || {};
return await eda.dmt_Project.openProject(a.project_uuid);

