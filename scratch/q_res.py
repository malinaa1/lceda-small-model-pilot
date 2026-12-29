"""在立创文库按关键词搜器件，过滤社区伪编号 C99xxxxxxx。用法：python scratch/q_res.py <sid> <kw>"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402


def main() -> int:
    sid = sys.argv[1]
    kw = sys.argv[2]
    code = """
const kw = KWW;
const r = await eda.lib_Device.search(kw, undefined, undefined, undefined, 40, 1);
const items = Array.isArray(r) ? r : ((r && (r.items || r.value || r.data)) || []);
return items.map((x) => ({
  lcsc: x.supplierId || x.lcsc || x.lcscId || '',
  name: x.name || x.title || '',
  desc: x.description || x.comment || '',
  foot: (x.footprint && x.footprint.name) || x.footprintName || '',
}));
""".replace("KWW", json.dumps(kw, ensure_ascii=False))
    res = executor.invoke(sid, code, timeout_ms=60000)
    rows = (res.get("value") or []) if res.get("ok") else []
    import re
    good = [r for r in rows if re.match(r"^C\d{3,}$", str(r.get("lcsc") or "")) and not str(r.get("lcsc")).startswith("C99")]
    print(f"raw={len(rows)} clean={len(good)}")
    if rows:
        print("  sample keys:", sorted(rows[0].keys()))
        print("  sample:", json.dumps(rows[0], ensure_ascii=False)[:400])
    for r in good[:20]:
        print(f"  {r['lcsc']:<12} {r['name'][:28]:<28} {r['desc'][:44]:<44} {r['foot'][:20]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
