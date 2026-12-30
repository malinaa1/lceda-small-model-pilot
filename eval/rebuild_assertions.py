# -*- coding: utf-8 -*-
"""eval/rebuild_assertions.py —— 用 template/library 的已验证网表重建 H01–H09 的断言

发现的问题（2026-12-31）：
  holdout_tasks.json 里 H01–H09 的 assertions 是手写的，和 template/library 的
  verified 模板对不上：H03/H07/H08 出现同一引脚被划进两个网络（D2.2 既在 CLAMP 又在 GND；
  U2.3 既在 TIMING 又在 PWM；U1.3 既在 TIMING 又在 BREATH），H02/H05 断言里多出模板没有
  的电容 C2/C3，H07–H09 断言少了 R2/R4/RP1 等 6–13 个器件。这种断言谁都不可能全过。

做法：expect_template 在模板库里有对应 json 的题，assertions 直接用模板的 nets（已验证）；
  H10–H12 无模板，保留原断言（已检查无重复引脚）；H13/H14 无断言。
输出：eval/holdout_tasks_v2.json
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "template/library"
SRC = ROOT / "eval/holdout_tasks.json"
DST = ROOT / "eval/holdout_tasks_v2.json"


def main():
    doc = json.loads(SRC.read_text(encoding="utf-8"))
    changed = []
    for t in doc["tasks"]:
        tb = t.get("expect_template")
        if not tb:
            continue
        p = LIB / ("%s.json" % tb)
        if not p.exists():
            continue
        tmpl = json.loads(p.read_text(encoding="utf-8"))
        nets = tmpl.get("nets") or {}
        if not nets:
            continue
        old = t.get("assertions") or {}
        if old != nets:
            changed.append((t["id"], len(old), len(nets)))
        t["assertions"] = nets
        t["assertions_source"] = "template/library/%s.json" % tb
    doc["schema"] = "holdout_v2"
    doc["note"] = "H01-H09 断言 = template/library 已验证网表；H10-H12 断言为手工设计（无模板）；H13/H14 行为题"
    DST.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    print("重建完成：%d 题断言变更 → %s" % (len(changed), DST.name))
    for c in changed:
        print("  %-34s 旧%d网 → 新%d网" % c)


if __name__ == "__main__":
    main()
