const a = __CLI__.args || {};
return await eda.dmt_Project.getProjectInfo(a.project_uuid);

