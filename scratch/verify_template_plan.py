"""单模板实测验真：清板确认干净 -> 按模板 place+steps 执行 -> 回读网表逐脚比对。"""
import json, sys, time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from actions import executor, schematic_verifier as sv  # noqa: E402
from eval.runner import _clear_board  # noqa: E402
from template import binder  # noqa: E402

SID = sys.argv[1]
TID = sys.argv[2] if len(sys.argv) > 2 else "single_ldo_with_indicator"
N_VAR = int(sys.argv[3]) if len(sys.argv) > 3 else 1


def is_clean(sid):
    comps = executor.execute_action("get_schematic_components", {}, sid).get("value") or {}
    wires = executor.execute_action("get_schematic_wires", {}, sid).get("value") or {}
    pins = [p for p in sv._netlist_pins(sv.snapshot_schematic(sid)["netlist"])]
    return (comps.get("count", 99) <= 1 and wires.get("count", 99) == 0 and len(pins) == 0)


def clean(sid):
    for k in range(4):
        _clear_board(sid)
        if is_clean(sid):
            return True, k
        print("  not clean, retry", k, flush=True)
    return False, 4


def pin_map(sid):
    out = {}
    for p in sv._netlist_pins(sv.snapshot_schematic(sid)["netlist"]):
        if p.get("net"):
            out[(p["designator"], str(p["pinNumber"]))] = p["net"]
    return out


t = json.loads((ROOT / "template" / "library" / f"{TID}.json").read_text(encoding="utf-8"))
ok_clean, tries = clean(SID)
print("clean:", ok_clean, "tries", tries)
base = t
for vi in range(N_VAR):
    t2 = json.loads(json.dumps(t, ensure_ascii=False))
    if vi > 0:
        rmap = {k: f"{k}_{vi}" for k in t2["nets"] if k != "GND"}
        t2 = binder._apply(t2, rmap)
    plan = binder.bind(TID, template=t2)
    expected = {}
    for net, pins in plan["nets"].items():
        for pin in pins:
            d, p = pin.split(".", 1)
            expected[(d, p)] = net
    actions = binder.plan_to_actions(plan)
    print(f"--- {TID} v{vi}: places {len(plan['places'])} steps {len(plan['steps'])} expected pins {len(expected)}")
    t0 = time.time()
    fails = []
    for a in actions:
        r = executor.execute_action(a["action"], a.get("arguments", {}), SID)
        if not r.get("ok"):
            fails.append((a["action"], a.get("arguments"), (r.get("error") or {}).get("message")))
            print("  FAIL", a["action"], json.dumps(a.get("arguments"), ensure_ascii=False)[:120], "->", (r.get("error") or {}).get("message"))
    act = pin_map(SID)
    desig = {d for d, _ in expected}
    act_k = {k: v for k, v in act.items() if k[0] in desig}
    missing = [(k, expected[k], act_k.get(k)) for k in expected if act_k.get(k) != expected[k]]
    extra = [(k, v) for k, v in act_k.items() if k not in expected]
    passed = not missing and not extra and not fails
    print(f"  RESULT passed={passed} pins {len(act_k)}/{len(expected)} {round(time.time()-t0,1)}s")
    if missing: print("  missing:", missing[:8])
    if extra: print("  extra:", extra[:8])
    # 落盘单模板验真报告，方便追踪每块模板当前版本是否实测通过
    import hashlib, datetime
    sha = hashlib.sha1(json.dumps(base, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    rep_dir = ROOT / "reports"
    rep_dir.mkdir(exist_ok=True)
    rep_p = rep_dir / f"verify_{TID}.json"
    rep = json.loads(rep_p.read_text(encoding="utf-8")) if rep_p.exists() else {}
    rep[f"v{vi}"] = {"passed": bool(passed), "missing": [(list(k), a, b) for k, a, b in missing],
                     "extra": [(list(k), b) for k, b in extra],
                     "fails": len(fails), "seconds": round(time.time() - t0, 1),
                     "template_sha1_12": sha,
                     "ts": datetime.datetime.now().isoformat(timespec="seconds")}
    rep_p.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    # 下一次变体前清板
    if vi < N_VAR - 1:
        ok2, _ = clean(SID)
        if not ok2:
            print("  CLEAN FAILED before next variant")
            break
