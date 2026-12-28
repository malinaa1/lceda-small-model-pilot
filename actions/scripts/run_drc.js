const a = __CLI__.args || {};
const strict = typeof a.strict === "boolean" ? a.strict : true;
const userInterface = typeof a.userInterface === "boolean" ? a.userInterface : false;
const includeVerboseError = typeof a.includeVerboseError === "boolean" ? a.includeVerboseError : true;

const result = await eda.pcb_Drc.check(strict, userInterface, includeVerboseError);
return {
  passed: includeVerboseError ? Array.isArray(result) && result.length === 0 : Boolean(result),
  strict,
  includeVerboseError,
  details: result,
};
