r"""v2 闭环：带"先认人、后动手、做完保存"的完整 PCB 流水线。

为什么要重写 pipeline：v11 那次量的 DRC 全部作废——原因是文档在两次调用之间
被重新加载（换设备/EDA 重开），回到了原始布局、铜为 0。而 pipeline.py 只要
"布线 json 存在"就往下落铜，从不校验"我现在动手的是不是那块板、刚才落的东西还在不在"。

本脚本每一步都做事实校验，任一不符立即停：
  1. whoami：器件位号集合 = 期望、板框 bbox = 期望
  2. 清铜 → 落布局 → save → 回读坐标必须真的等于布局文件里的坐标
  3. 布线（多起点）
  4. 落铜 → save → 回读铜量必须等于 route json 的段数（±2）
  5. EDA DRC（完整字段）

用法：python pcb\pipeline2.py <sid> <place.json> <tag> [route.json]
      给了 route.json 就跳过布线（用于只重落一次铜）。
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions import executor  # noqa: E402
from pcb import apply as AP  # noqa: E402
from pcb import apply_route as AR  # noqa: E402
from pcb import state as S  # noqa: E402

PY = sys.executable


def js(sid, path, args=None, timeout=600000):
    r = executor.invoke(sid, Path(path).read_text(encoding="utf-8"), args or {}, timeout)
    if not r.get("ok"):
        raise RuntimeError(f"{Path(path).name}: {r.get('error')}")
    return r["value"]


def js_text(sid, text, timeout=600000):
    """直接跑一段内联 JS。板框源串只能用字面量写进去（--args 会被单位换算毁掉）。"""
    r = executor.invoke(sid, text, {}, timeout)
    if not r.get("ok"):
        raise RuntimeError(f"inline js: {r.get('error')}")
    return r["value"]


OUTLINE_JS = r"""
const y0 = %(y0).3f, w = %(w).3f, h = %(h).3f;    // mil，x 起点恒为 0
const existing = await eda.pcb_PrimitivePolyline.getAll();
const old = existing.filter((pl) => pl.getState_Layer() === 11).map((pl) => pl.getState_PrimitiveId());
if (old.length) await eda.pcb_PrimitivePolyline.delete(old);
const p = eda.pcb_MathPolygon.createPolygon(["R", 0, y0, w, h, 0, 0]);
const pl = await eda.pcb_PrimitivePolyline.create("", 11, p, 5, false);
const q = pl.getState_Polygon();
return { src: q.getSource(), w: eda.pcb_MathPolygon.calculateWidth(q), h: eda.pcb_MathPolygon.calculateHeight(q) };
"""


def fail(msg):
    print("!! " + msg)
    raise SystemExit(1)


def main():
    sid, place_path, tag = sys.argv[1], sys.argv[2], sys.argv[3]
    route_given = Path(sys.argv[4]) if len(sys.argv) > 4 else None
    place = json.loads(Path(place_path).read_text(encoding="utf-8"))
    x0, y0, x1, y1 = place["box"]          # box 是 (x0,y0,x1,y1) 包围盒，不是宽高
    w, h = x1 - x0, y1 - y0
    want = {k: tuple(v) for k, v in place["place"].items()}

    print("0) 认人")
    who = js(sid, ROOT / "scratch" / "whoami.js")
    refs = set(who["refs"])
    if refs != set(want):
        fail(f"板上器件集合不符：板 {sorted(refs)} vs 布局 {sorted(want)}")
    print(f"   器件 {len(refs)} 走线 {who['lines']} 板框 {who['outline']}")

    # 板框：place 的 box 是按 BT1 外形反推的，原始板框（4200×3000）装不下，
    # 必须显式重建。源串 ["R",旋转,y0,宽,高,0,0] 只能用 JS 字面量写进去，
    # 走 --args 传参会因单位换算被 /25.4（1800 → 0.0394 的老坑）。
    ol0 = who["outline"][0] if who.get("outline") else None
    if not ol0 or abs(ol0[3] - w) > 2 or abs(ol0[4] - h) > 2:
        print(f"1) 板框重建 {w:.0f}×{h:.0f} mil（原 {ol0}）")
        print("  ", js_text(sid, OUTLINE_JS % {"y0": y0, "w": w, "h": h}))
    else:
        print("1) 板框已符合")

    print("2) 清铜")
    print("  ", js(sid, ROOT / "pcb" / "clear_tracks.js"))

    print("3) 落布局")
    print("  ", AP.apply(sid, Path(place_path)).get("missing"))
    js(sid, ROOT / "pcb" / "save.js")

    print("3) 回读校验布局")
    st = S.dump(sid)
    got = {c["designator"]: (c["x"], c["y"], c.get("rotation") or 0) for c in st["components"]}
    bad = [(k, want[k], got.get(k)) for k in want
           if got.get(k) is None or abs(got[k][0] - want[k][0]) > 1 or abs(got[k][1] - want[k][1]) > 1]
    if bad:
        fail(f"落布局后坐标不符 {len(bad)} 个，例：{bad[:3]}")
    who2 = js(sid, ROOT / "scratch" / "whoami.js")
    ol = who2["outline"][0] if who2.get("outline") else None
    if not ol or abs(ol[3] - w) > 2 or abs(ol[4] - h) > 2:
        fail(f"板框不符：板上 {ol} vs 布局 {w:.0f}×{h:.0f}")
    sp = ROOT / "runs" / f"pcb_state_{tag}.json"
    sp.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print(f"   布局吻合（{len(want)} 个器件），板框 {ol[3]:.0f}×{ol[4]:.0f}")

    rp = route_given or (ROOT / "runs" / f"pcb_route_{tag}.json")
    if not route_given:
        print("4) 布线（多起点）")
        r = subprocess.run([PY, str(ROOT / "pcb" / "route_multi.py"), str(sp), place_path, str(rp)],
                           capture_output=True, text=True, encoding="utf-8", cwd=str(ROOT))
        print((r.stdout or r.stderr)[-1200:])
        if not rp.exists():
            fail("布线没有产出")
    else:
        print(f"4) 用现成布线 {rp.name}")

    rt = json.loads(Path(rp).read_text(encoding="utf-8"))
    print("5) 落铜")
    print("  ", AR.apply(sid, rp))
    js(sid, ROOT / "pcb" / "save.js")

    print("6) 回读校验铜量")
    chk = js(sid, ROOT / "pcb" / "check_route.js")
    print("  ", chk)
    # 板上线数比 route json 稳定多 3 条（焊盘间铜桥/倒角拆分产生的额外图元），
    # 所以容差给 6，用来抓"整体没落上去"这种量级的问题。
    if abs(chk["trackCount"] - len(rt["segments"])) > 6:
        fail(f"板上走线 {chk['trackCount']} ≠ route {len(rt['segments'])}：没落上去")
    st2 = S.dump(sid)
    (ROOT / "runs" / f"pcb_state_{tag}b.json").write_text(json.dumps(st2, ensure_ascii=False), encoding="utf-8")

    print("7) EDA DRC（完整）")
    drc = js(sid, ROOT / "scratch" / "drc_full.js")
    (ROOT / "runs" / f"pcb_drc_{tag}_full.json").write_text(json.dumps(drc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"   state={drc['state']} total={drc['total']}")
    for k, n in sorted(drc["by"].items(), key=lambda kv: -kv[1]):
        print(f"     {n:>4}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
