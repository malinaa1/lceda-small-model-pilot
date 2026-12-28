const a = __CLI__.args || {};
const strict = typeof a.strict === "boolean" ? a.strict : true;
const includeVerboseError = typeof a.includeVerboseError === "boolean" ? a.includeVerboseError : true;

let result = null;
let error = null;
try {
  result = await eda.sch_Drc.check(strict, false, includeVerboseError);
} catch (e) {
  error = String(e);
  try {
    result = await eda.sch_Drc.check();
  } catch (e2) {
    error = error + " | " + String(e2);
  }
}

if (error && result == null) {
  throw new Error("sch_Drc.check 调用失败：" + error);
}

const isArray = Array.isArray(result);
return {
  passed: isArray ? result.length === 0 : Boolean(result),
  strict,
  resultType: isArray ? "array" : typeof result,
  details: isArray ? result : result,
};
