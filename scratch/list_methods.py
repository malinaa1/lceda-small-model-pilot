"""列出某个 API 类的方法表（名/是否有备注/说明）。

用法: python scratch/list_methods.py SCH_Document [过滤词]
"""
import json
import re
import subprocess
import sys

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"


def main() -> int:
    cls = sys.argv[1]
    key = sys.argv[2] if len(sys.argv) > 2 else ""
    p = subprocess.run(
        [EXE, "doc", "api", "--class-name", cls],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    m = re.search(r'\{"ok".*', p.stdout, re.S)
    if not m:
        print("NO_JSON:", (p.stdout or "")[:300])
        return 1
    d = json.loads(m.group(0))
    v = d.get("value") or {}
    ms = v.get("methods") or []
    print(f"{cls}: {len(ms)} methods")
    for x in ms:
        if key and key.lower() not in x["name"].lower():
            continue
        print(f"  {x['name']:34s} remarks={x.get('hasRemarks')}  {x.get('comment')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
