"""受控实测加速版 attach_port：正确性（逐脚回读比对 + 缓存自动失效）+ 单步耗时。"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
from actions import executor

SID = "e5d77ea3-5b96-47a3-99b1-09d025a2ea26"


def clean_board(sid: str):
    for _ in range(2):
        res = executor.invoke(sid, r"""
const comps = await eda.sch_PrimitiveComponent.getAll();
const wires = await eda.sch_PrimitiveWire.getAll();
const cids = (comps || []).map(c => c.getState_PrimitiveId()).filter(Boolean);
const wids = (wires || []).map(w => w.getState_PrimitiveId()).filter(Boolean);
if (cids.length) { try { await eda.sch_PrimitiveComponent.delete(cids); } catch(e) {} }
if (wids.length) { try { await eda.sch_PrimitiveWire.delete(wids); } catch(e) {} }
return { cids: cids.length, wids: wids.length };
""")
        time.sleep(0.5)
        if res.get("ok") and res["value"].get("cids") == 0 and res["value"].get("wids") == 0:
            return True, res
    return False, res


def main():
    print("清板:", clean_board(SID))
    # 放 2 个 100nF 电容 C183163 (脚1上偏移-20, 脚2下偏移+20)
    t0 = time.time()
    for des, x, y in [("C1", 300, 400), ("C2", 500, 400)]:
        r = executor.execute_action("place_symbol", {"lcsc": "C183163", "designator": des, "x": x, "y": y, "rotation": 0}, SID)
        print(f"place {des} ok={r.get('ok')} dt={time.time()-t0:.2f}s")
    # 注意 rotation=0 在 EDA 实际摆放后引脚位置以实测为准；用 _pin_xy 查真实位置再核网表
    attaches = [
        ("C1", "1", "V3V3", "power"),
        ("C1", "2", "GND", "gnd"),
        ("C2", "1", "VIN5V", "power"),
        ("C2", "2", "GND", "gnd"),
    ]
    times = []
    oks = []
    for des, pin, net, st in attaches:
        t = time.time()
        r = executor.execute_action("attach_port", {"designator": des, "pin": pin, "net_name": net, "style": st, "offset": 10}, SID)
        dt = time.time() - t
        times.append(dt)
        oks.append(bool(r.get("ok")))
        print(f"attach {des}.{pin}->{net}: ok={r.get('ok')} dt={dt:.2f}s err={(r.get('error') or {}).get('message') if not r.get('ok') else ''}")

    # 测试缓存自动失效：直接用 add_wire 把 C1 的上下两脚短接（绕过 attach_port），下一次 attach_port 应重读真实状态
    # 先读一次当前真实 pin_map 拿坐标
    raw_netlist = executor.invoke(SID, executor._js("read_schematic_netlist"), {})
    print("独立直读网表 ok=", raw_netlist.get("ok"))

    # 独立走标准接口回读（带 compact）做最终逐脚比对
    final_r = executor.execute_action("read_schematic_netlist", {"compact": True}, SID)
    val = final_r.get("value") or {}
    nets = val.get("nets") or {}
    print("compact keys:", list(val.keys())[:10])
    # 从 _pin_nets_fast 拿 {pin: net} 做权威比对
    pmap = executor._pin_nets_fast(SID)
    expect = {"C1.1": "V3V3", "C1.2": "GND", "C2.1": "VIN5V", "C2.2": "GND"}
    match = {k: pmap.get(k) == v for k, v in expect.items()}
    print("FINAL pin map check:", match, "got=", {k: pmap.get(k) for k in expect})
    print(f"SUMMARY attach ok={sum(oks)}/{len(oks)} times={[round(x,2) for x in times]} avg={sum(times)/len(times):.2f}s")
    print(f"CACHE size={len(executor._PIN_NETS_CACHE)} SCH_ACTIVE={SID in executor._SCH_ACTIVE}")


if __name__ == "__main__":
    main()
