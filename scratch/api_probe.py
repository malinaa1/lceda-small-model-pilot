"""查询 EDA CLI 的 API 文档，输出干净 JSON（屏蔽 crashpad 噪声）。

用法:
  python scratch/api_probe.py --class-name SCH_Document --method-name getPrimitivesInRegion
  python scratch/api_probe.py --search netlabel
"""
import json
import re
import subprocess
import sys

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"


def main() -> int:
    p = subprocess.run(
        [EXE, "doc", "api", *sys.argv[1:]],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    m = re.search(r'\{"ok".*', p.stdout, re.S)
    if not m:
        print("NO_JSON:", (p.stdout or "")[:400])
        return 1
    d = json.loads(m.group(0))
    print(json.dumps(d, ensure_ascii=False, indent=1)[:4000])
    return 0 if d.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
