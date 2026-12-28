const a = __CLI__.args || {};
const fileName = a.fileName || "Board_3D";
const fileType = a.fileType || "step";

const file = await eda.pcb_ManufactureData.get3DFile(
  fileName,
  fileType,
  ["Component Model"],
  "Outfit",
  true
);
if (!file) throw new Error("STEP 导出失败，返回为空");

const buf = await file.arrayBuffer();
const bytes = new Uint8Array(buf);
let binary = "";
const chunk = 0x8000;
for (let i = 0; i < bytes.length; i += chunk) {
  binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
}

return {
  fileName: file.name || fileName,
  mime: file.type || "",
  size: buf.byteLength,
  base64: btoa(binary),
};
