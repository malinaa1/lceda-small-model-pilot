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
# 题面里标明「1、2（无极性）」的二端件：R / C；二极管/指示灯：D / LED
# 这些器件的 1↔2 互换是合法的，判卷时必须允许（否则会把正确解判错）
FLIPPABLE = {"R", "C", "D", "LED"}


def _flipped(pin):
    return {"1": "2", "2": "1"}.get(pin, pin)


def try_align(pred, ref, strict_names=False, lcsc_map=None):
    pin2net, pred_pins = build_pred_index(pred)
    pred_refs = sorted(pred_pins)
    rrefs = sorted({r for pins in ref.values() for r, _ in pins})
    lcsc_map = lcsc_map or {}
    cands = {}
    for r in rrefs:
        if strict_names:
            cands[r] = [r] if r in pred_refs else []
        else:
            c = cls_of(r)
            # 同 LCSC（同型号同值）器件之间允许互换角色，例如两颗 0603 电阻
            same_lcsc = [p for p in pred_refs
                         if lcsc_map.get(p) and lcsc_map.get(p) == lcsc_map.get(r)]
            if same_lcsc:
                cands[r] = sorted(same_lcsc)
            else:
                same = sorted([p for p in pred_refs if cls_of(p) == c])
                cands[r] = same if same else sorted(pred_refs)

    net_of = {}
    for name, pins in ref.items():
        for r, pin in pins:
            net_of.setdefault(r, set()).add((name, pin))

    assign = {}   # r -> (pr, flip)
    used = set()

    def can_flip(r, pr):
        """二端件（断言里只用到 1/2 两脚、预测里也只有 1/2 两脚）允许 1↔2 换向。"""
        gp = {p for _, p in net_of.get(r, ())}
        pp = pred_pins.get(pr, set())
        return gp <= {"1", "2"} and pp == {"1", "2"}

    def consistent():
        bucket = {}
        for r, (pr, flip) in assign.items():
            for name, pin in net_of.get(r, ()):
                pp = _flipped(pin) if flip else pin
                got = pin2net.get((pr, pp))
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
            flips = (False, True) if can_flip(r, pr) else (False,)
            for flip in flips:
                assign[r] = (pr, flip)
                used.add(pr)
                if consistent() and dfs(i + 1):
                    return True
                used.discard(pr)
                del assign[r]
        return False

    if not all(cands[r] for r in rrefs):
        return False, "缺器件：" + ",".join(r for r in rrefs if not cands[r])
    if dfs(0):
        fl = [r for r, (pr, f) in assign.items() if f]
        return True, "一致" + ("（允许换向：%s）" % ",".join(fl) if fl else "")
    return False, "连接关系不符"


def main():
    args = sys.argv[1:]
    d = ROOT / "eval/harness_pack/runs/deepseek-harness"
    if "--dir" in args:
        d = Path(args[args.index("--dir") + 1])
        if not d.is_absolute():
            d = ROOT / d
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    lmap_path = ROOT / "eval/ref_lcsc_map.json"
    lmap = json.loads(lmap_path.read_text(encoding="utf-8")) if lmap_path.exists() else {}
    tot = ok_n = 0
    rows = []
    for t in tasks:
        if t.get("excluded"):
            rows.append((t["id"], "SKIP", t.get("exclude_reason", "断言不可靠")))
            continue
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
        ok, why = try_align(pred, ref, lcsc_map=lmap.get(t["id"]))
        ok_n += ok
        rows.append((t["id"], "PASS" if ok else "FAIL", why))
    print("== 按题面 v2（位号/引脚表已给）判卷 ==")
    for r in rows:
        print("%-36s %-5s %s" % r)
    print("\n通过 %d / %d = %.0f%%" % (ok_n, tot, 100.0 * ok_n / max(1, tot)))


if __name__ == "__main__":
    main()


