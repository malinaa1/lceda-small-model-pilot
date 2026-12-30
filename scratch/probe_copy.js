// 探 copyProject 的参数（先空参调用，从报错里读签名），不真正建工程。
try {
  const r = await eda.dmt_Project.copyProject();
  return { called: true, ret: typeof r === "string" ? r.slice(0, 300) : r };
} catch (e) {
  return { err: String(e.message || e) };
}
