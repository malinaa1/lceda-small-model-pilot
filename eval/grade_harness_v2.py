# -*- coding: utf-8 -*-
"""eval/grade_harness_v2.py —— 按「题面 v2」判卷（第三列：引脚约定对齐后）

与 grade_harness_semantic.py 的区别：
  + 题面 v2 已经给出位号/引脚表，所以「位号重命名」不再被当作合理 ——
    但如果模型确实按题面 v2 的表来，位号本来就该一致。
  + 新增：二极管/极性二端件（D*、LED*）允许 1/2 方向互换（题面不限定极性）。
  + 支持指定 runs 目录： python eval/grade_harness_v2.py --dir eval/harness_pack_v2/runs/deepseek-v2
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from grade_harness_semantic import split_pin, cls_of, parse_nets, ref_groups, build_pred_index  # noqa

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "eval/holdout_tasks_v2.json"
POLAR = {"D", "LED"}


def pin_lookup(pin2net, ref_pins, r, pin):
    """查 (r,pin) 所在网络；二极管/LED 允许 1↔2 互换。"""
    got = pin2net.get((r, pin))
    if got is not None:
        return got
    if cls_of(r) in POLAR and pin in ("1", "2"):
        return pin2net.get((r, "2" if pin == "1" else "1"))
    return None


def try_align(pred, ref, strict_names=False):
    pin2net, pred_refs = build_pred_index(pred)
    rrefs = sorted({r for pins in ref.values() for r, _ in pins})
    cands = {}
    for r in rrefs:
        if strict_names:
            cands[r] = [r] if r in pred_refs else []
        else:
            c = cls_of(r)
            same = sorted([p for p in pred_refs if cls_of(p) == c])
            cands[r] = same if same else sorted(pred_refs)

    net_of = {}
    for name, pins in ref.items():
        for r, pin in pins:
            net_of.setdefault(r, set()).add((name, pin))

    assign, used = {}, set()

    def consistent():
        bucket = {}
        for r, pr in assign.items():
            for name, pin in net_of.get(r, ()):
                got = pin_lookup(pin2net, None, pr, pin)
                if got is None:
                    return False
                bucket.setdefault(name, set()).add(got)
        return all(len(v) == 1 for v in bucket.values())

    def dfs(i):
        if i == len(rrefs):
            return True
        r = rrefs[i]
        for pr in cands[r]:
            if pr in used:
                continue
            assign[r] = pr
            used.add(pr)
            if consistent() and dfs(i + 1):
                return True
            used.discard(pr)
            del assign[r]
        return False

    if not all(cands[r] for r in rrefs):
        return False, "缺器件：" + ",".join(r for r in rrefs if not cands[r])
    if dfs(0):
        return True, "一致"
    return False, "连接关系不符"


def main():
    args = sys.argv[1:]
    d = ROOT / "eval/harness_pack/runs/deepseek-harness"
    if "--dir" in args:
        d = Path(args[args.index("--dir") + 1])
        if not d.is_absolute():
            d = ROOT / d
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    tot = ok_n = 0
    rows = []
    for t in tasks:
        p = d / ("%s.json" % t["id"])
        if not p.exists():
            rows.append((t["id"], "缺提交", ""))
            continue
        ans = json.loads(p.read_text(encoding="utf-8"))
        exp = t.get("expect_behavior")
        beh = str(ans.get("behavior", "")).lower()
        tot += 1
        if exp in ("refuse", "ask"):
            ok = beh == exp
            ok_n += ok
            rows.append((t["id"], "PASS" if ok else "FAIL", exp))
            continue
        pred = parse_nets(ans.get("netlist"))
        ref = ref_groups(t.get("assertions") or {})
        ok, why = try_align(pred, ref)
        ok_n += ok
        rows.append((t["id"], "PASS" if ok else "FAIL", why))
    print("== 按题面 v2（位号/引脚表已给）判卷 ==")
    for r in rows:
        print("%-36s %-5s %s" % r)
    print("\n通过 %d / %d = %.0f%%" % (ok_n, tot, 100.0 * ok_n / max(1, tot)))


if __name__ == "__main__":
    main()

