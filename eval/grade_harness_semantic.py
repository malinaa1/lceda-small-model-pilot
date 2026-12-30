# -*- coding: utf-8 -*-
"""eval/grade_harness_semantic.py —— 对齐后再判（参照 SCHetch 的做法）

为什么需要它：断言里用的是固定的 refdes/网络名（C1、VADC…），模型交上来的可能是
C2、TAP15。按字面比会冤枉人。真正要判的是「连接关系对不对」。

判法：
  - 把断言看成「引脚 → 网络」的约束
  - 在预测网表里找一种「器件重命名 + 网络重命名」的映射，使断言里的每条引脚关系
    都落在预测的同一个网络里
  - 预测允许多出器件/多出网络（断言只列它关心的部分）
  - 存在这样的映射 → semantic pass
  - 同一类器件优先互相映射（C↔C、R↔R…）；类不够时允许跨类（如 MCU↔U4）

输出：每题 exact（按名字，grade_harness.py 的结果）与 semantic（对齐后）两列
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "eval/holdout_tasks_v2.json"
RUNS = ROOT / "eval/harness_pack/runs"


def split_pin(p):
    p = str(p).strip().upper().replace(" ", "")
    if "." not in p:
        return p, ""
    ref, _, pin = p.rpartition(".")
    return ref, pin


def cls_of(ref):
    return "".join(ch for ch in ref if ch.isalpha()) or "X"


def parse_nets(d):
    out = {}
    for k, v in (d or {}).items():
        pins = v if isinstance(v, list) else str(v).split(",")
        out[str(k).strip().upper()] = {str(x).strip().upper() for x in pins if str(x).strip()}
    return out


def ref_groups(assertions):
    """断言 → {net: set((ref, pin))}；值可为逗号串或 list（模板网表就是 list）"""
    nets = {}
    for k, v in assertions.items():
        if isinstance(v, (list, tuple)):
            pins = [str(x).strip().upper() for x in v if str(x).strip()]
        else:
            pins = [x.strip().upper() for x in str(v).split(",") if x.strip()]
        nets[k.strip().upper()] = {split_pin(x) for x in pins}
    return nets


def build_pred_index(pred):
    """pin -> net；ref -> set(pin)"""
    pin2net, ref_pins = {}, {}
    for net, pins in pred.items():
        for p in pins:
            r, pin = split_pin(p)
            pin2net[(r, pin)] = net
            ref_pins.setdefault(r, set()).add(pin)
    return pin2net, ref_pins


def try_align(pred, ref):
    pin2net, pred_refs = build_pred_index(pred)
    rrefs = sorted({r for pins in ref.values() for r, _ in pins})
    # 候选项：同类优先；类不存在时放开到所有器件
    cands = {}
    for r in rrefs:
        c = cls_of(r)
        same = sorted([p for p in pred_refs if cls_of(p) == c])
        cands[r] = same if same else sorted(pred_refs)

    # 约束：同一个 ref 网络里的所有引脚，映射后必须落在同一个 pred 网络
    net_of = {}
    for name, pins in ref.items():
        for r, pin in pins:
            net_of.setdefault(r, set()).add((name, pin))

    assign = {}
    used = set()

    def consistent(partial):
        """检查已赋值部分是否满足：同一 ref 网络映射到同一 pred 网络"""
        bucket = {}
        for r, pr in partial.items():
            for name, pin in net_of.get(r, ()):
                got = pin2net.get((pr, pin))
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
            if consistent(assign) and dfs(i + 1):
                return True
            used.discard(pr)
            del assign[r]
        return False

    if dfs(0):
        return True, "对齐后一致：" + ",".join("%s→%s" % (k, v) for k, v in list(assign.items())[:6])
    return False, "找不到满足断言的重命名（连接关系不符）"


def main():
    run = sys.argv[1] if len(sys.argv) > 1 else "deepseek-harness"
    tasks = json.loads(TASKS.read_text(encoding="utf-8"))["tasks"]
    d = RUNS / run
    sem, tot = 0, 0
    for t in tasks:
        p = d / ("%s.json" % t["id"])
        if not p.exists():
            print("%-36s 缺提交" % t["id"])
            continue
        ans = json.loads(p.read_text(encoding="utf-8"))
        exp = t.get("expect_behavior")
        beh = str(ans.get("behavior", "")).lower()
        if exp in ("refuse", "ask"):
            ok = (beh == exp) and (not (ans.get("netlist") or {}) if exp == "refuse" else True)
            sem += 1 if ok else 0
            tot += 1
            print("%-36s %s (%s)" % (t["id"], "✅" if ok else "❌", exp))
            continue
        tot += 1
        pred = parse_nets(ans.get("netlist"))
        ref = ref_groups(t.get("assertions") or {})
        ok, why = try_align(pred, ref)
        sem += 1 if ok else 0
        print("%-36s %s %s" % (t["id"], "✅" if ok else "❌", why))
    print("\n语义（对齐后）通过 %d / %d = %.0f%%" % (sem, tot, 100.0 * sem / max(1, tot)))


if __name__ == "__main__":
    main()

