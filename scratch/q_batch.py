"""批量查料号：一次 invoke 搜多个关键词，过滤社区伪编号 C99xxxxxxx。

用法：python scratch/q_batch.py <sid> <kw1> <kw2> ...
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402

CODE = """
const kws = KWS;
const out = {};
for (const kw of kws) {
  let rows = [];
  try {
    const r = await eda.lib_Device.search(kw, undefined, undefined, undefined, 30, 1);
    rows = Array.isArray(r) ? r : ((r && (r.items || r.value || r.data)) || []);
  } catch (e) {
    out[kw] = { error: String(e && e.message || e) };
    continue;
  }
  out[kw] = rows.map((x) => ({
    lcsc: x.supplierId || x.lcsc || x.lcscId || '',
    name: x.name || x.title || '',
    desc: (x.description || x.comment || '').slice(0, 60),
    foot: (x.footprint && x.footprint.name) || x.footprintName || '',
  }));
}
return out;
"""


def main() -> int:
    sid = sys.argv[1]
    kws = sys.argv[2:]
    code = CODE.replace("KWS", json.dumps(kws, ensure_ascii=False))
    res = executor.invoke(sid, code, timeout_ms=120000)
    data = res.get("value") or {}
    for kw in kws:
        rows = data.get(kw) or []
        if isinstance(rows, dict):
            print(f"### {kw}  ERROR {rows.get('error')}")
            continue
        good = [
            r for r in rows
            if re.match(r"^C\d{3,}$", str(r.get("lcsc") or "")) and not str(r.get("lcsc")).startswith("C99")
        ]
        print(f"### {kw}  raw={len(rows)} clean={len(good)}")
        for r in good[:12]:
            print(f"  {r['lcsc']:<11} {r['name'][:26]:<26} {r['desc'][:40]:<40} {r['foot'][:18]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
