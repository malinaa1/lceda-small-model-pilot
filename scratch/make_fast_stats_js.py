import re
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
v4 = (ROOT / "actions/scripts/pcb_stats_v4.js").read_text(encoding="utf-8")
# 去掉 stackup 260 字符截断，保留完整层叠数据
v4 = v4.replace("JSON.stringify(await eda.pcb_Layer.getStackup()).slice(0, 260)",
                "JSON.stringify(await eda.pcb_Layer.getStackup())")

header = """// pcb_stats_v4b.js —— 防卡死高速版：保留 pcb_stats_v4.js 全部 PCB 统计口径，加硬超时、不逐页开原理图拖死
const withTimeout = (p, ms, tag) => Promise.race([
  Promise.resolve(p),
  new Promise((_, rej) => setTimeout(() => rej(new Error("timeout:" + (tag || "op"))), ms))
]);
"""
v4 = header + v4
# 给 openDoc 加 withTimeout（openDoc 定义在 v4 顶部）
v4 = re.sub(
    r"async function openDoc\(uuid, budget\) \{.*?\n\}",
    """async function openDoc(uuid, budget) {
  const b = budget || 6000;
  const tab = await withTimeout(eda.dmt_EditorControl.openDocument(uuid), b, "openDocument");
  if (!tab) throw new Error("no-tab");
  await withTimeout(eda.dmt_EditorControl.activateDocument(tab), 5000, "activateDocument");
  try { await withTimeout(eda.dmt_EditorControl.waitForDocumentReady(tab, b), b, "waitReady"); } catch (e) {}
  return tab;
}""",
    v4, flags=re.S,
)

# 从 "let net = null, err2 = null;" 开始截断原理图遍历尾部，直接返回 PCB 统计 + 页数元数据
idx = v4.find("let net = null, err2 = null;")
assert idx != -1, "tail anchor not found"
v4 = v4[:idx] + """const net = { sch_pages: schPages };
return { picked: pcbU, board: target.name, sch_uuid: schU, boards: boards.length, stats: stats, net: net, err_pcb: err1, err_sch: "skipped_for_speed" };
"""

(ROOT / "scratch/pcb_stats_v4b.js").write_text(v4, encoding="utf-8")
print("wrote fast non-blocking pcb_stats_v4b.js, len=", len(v4))
