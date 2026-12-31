# -*- coding: utf-8 -*-
"""从立创开源广场探索页 SSR 数据批量抓取候选工程 uuid/name/path，去重已跑过的工程。
用法: python scratch/fetch_oshwhub_candidates.py [max_pages]
输出: data/oshwhub/explore_candidates.json
"""
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
OUT = ROOT / "data" / "oshwhub" / "explore_candidates.json"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"}


def extract_projects(html_text: str):
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', html_text, re.S)
    found = {}
    if m:
        try:
            d = json.loads(m.group(1))

            def walk(o):
                if isinstance(o, dict):
                    if isinstance(o.get("uuid"), str) and len(o["uuid"]) == 32 and o.get("name"):
                        found[o["uuid"]] = {"uuid": o["uuid"], "name": o.get("name") or "", "path": o.get("path") or ""}
                    for v in o.values():
                        walk(v)
                elif isinstance(o, list):
                    for v in o:
                        walk(v)

            walk(d)
        except Exception:
            pass
    # 后备：正则抓 path/uuid 组合
    if len(found) < 10:
        for mm in re.finditer(r'"uuid"\s*:\s*"([0-9a-f]{32})"', html_text):
            u = mm.group(1)
            seg = html_text[max(0, mm.start() - 200):mm.end() + 300]
            pm = re.search(r'"name"\s*:\s*"([^"]+)"', seg)
            found.setdefault(u, {"uuid": u, "name": pm.group(1) if pm else "", "path": ""})
    return list(found.values())


def main():
    max_pages = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    existing = {}
    if OUT.exists():
        try:
            for r in json.loads(OUT.read_text(encoding="utf-8")):
                existing[r["uuid"]] = r
        except Exception:
            pass

    # 已入库/已尝试 uuid 集合，用于跳过重复
    done_uuids = set()
    for fp in (ROOT / "data" / "oshwhub").glob("fingerprints*.jsonl"):
        for ln in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(ln)
                if r.get("uuid"):
                    done_uuids.add(r["uuid"])
            except Exception:
                pass

    s = requests.Session()
    s.headers.update(H)
    urls = []
    for p in range(1, max_pages + 1):
        urls.append(f"https://oshwhub.com/explore?page={p}")
    # 分类探索页常见路由（尽量覆盖不同品类）
    for slug in ["power", "mcu", "audio", "computer", "diy", "instrument", "home", "iot", "robot", "others"]:
        for p in range(1, 6):
            urls.append(f"https://oshwhub.com/explore/{slug}?page={p}")

    empty_streak = 0
    for idx, u in enumerate(urls):
        try:
            r = s.get(u, timeout=15)
            items = extract_projects(r.text)
            new_cnt = 0
            for it in items:
                if it["uuid"] not in existing:
                    it["sourceUrl"] = u
                    existing[it["uuid"]] = it
                    new_cnt += 1
            if idx % 10 == 0 or new_cnt > 0:
                print(f"[{idx+1}/{len(urls)}] {u} -> items={len(items)} new={new_cnt} totalUniq={len(existing)}", flush=True)
            OUT.write_text(json.dumps(list(existing.values()), ensure_ascii=False, indent=2), encoding="utf-8")
            if new_cnt == 0:
                empty_streak += 1
            else:
                empty_streak = 0
            if empty_streak >= 12:
                print("连续 12 页无新增，停止翻页", flush=True)
                break
        except Exception as e:
            print(f"[{idx+1}] ERR {u}: {str(e)[:80]}", flush=True)
        time.sleep(0.35)

    fresh = [v for u, v in existing.items() if u not in done_uuids]
    print(f"DONE: 累计唯一候选 {len(existing)}，其中未剖解过的新候选 {len(fresh)}", flush=True)


if __name__ == "__main__":
    main()
