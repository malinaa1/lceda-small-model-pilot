"""布线质量评分 + 参数扫参：同一布局下多组参数/顺序各跑一遍，挑分数最低的。

工程师眼里"好布线"的量化口径（这批参数就是按用户骂的"贪吃蛇、一上一下抖"定的）：
  失败边       —— 一票否决级
  过孔数       —— 换层越多越难看、越贵
  短碎段(<40mil) —— "抖动"的直接度量：一段线里塞满小碎步就是锯齿
  拐角数       —— 每拐一次都是一个焊盘级风险点
  总长度       —— 同分情况下短的赢
分数 = 失败*5000 + 过孔*12 + 碎段*6 + 拐角*1.5 + 长度/400
"""
import json, math, os, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def score(rt):
    segs = rt["segments"]
    vias = rt["vias"]
    tiny = 0
    corners = 0
    total = 0.0
    for net, layer, x1, y1, x2, y2, w in segs:
        L = math.hypot(x2 - x1, y2 - y1)
        total += L
        if L < 40:
            tiny += 1
    prev = None
    for s in segs:
        d = (round(s[4] - s[2], 1), round(s[5] - s[3], 1))
        if prev is not None and d != prev:
            corners += 1
        prev = d
    f = len(rt["failed"])
    sc = f * 5000 + len(vias) * 12 + tiny * 6 + corners * 1.5 + total / 400
    return {
        "score": round(sc, 1), "failed": f, "vias": len(vias), "segs": len(segs),
        "tiny": tiny, "corners": corners, "len": round(total), "tech": rt["tech"],
    }


def main():
    st = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    box = tuple(json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))["box"])
    out_dir = ROOT / "runs"
    results = []
    # (名字, 环境变量, 布序覆盖)
    configs = [
        ("base", {}, None),
        ("turn3", {"LCEDA_TURN_COST": "3"}, None),
        ("turn6", {"LCEDA_TURN_COST": "6"}, None),
        ("turn10", {"LCEDA_TURN_COST": "10"}, None),
        ("turn6_clear20", {"LCEDA_TURN_COST": "6", "LCEDA_CLEAR": "20"}, None),
        ("turn6_vref_first", {"LCEDA_TURN_COST": "6"}, {"VREF": 0, "TAP": 0}),
    ]
    for name, env, order in configs:
        saved = {k: os.environ.get(k) for k in ("LCEDA_CLEAR", "LCEDA_PAD_CLEAR", "LCEDA_TRACK_W", "LCEDA_TURN_COST")}
        for k, v in env.items():
            os.environ[k] = v
        for m in list(sys.modules):
            if m == "pcb.route":
                del sys.modules[m]
        from pcb.route import route  # noqa
        t0 = time.time()
        rt = route(st, box, order)
        rt["segments"] = rt["segments"]
        sc = score(rt)
        sc["name"] = name
        sc["sec"] = round(time.time() - t0, 1)
        results.append((sc, rt))
        print(json.dumps(sc, ensure_ascii=False), flush=True)
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    results.sort(key=lambda r: r[0]["score"])
    best, rt = results[0]
    dst = out_dir / "pcb_route_best.json"
    dst.write_text(json.dumps(rt, ensure_ascii=False), encoding="utf-8")
    print("BEST", json.dumps(best, ensure_ascii=False), "->", dst)


if __name__ == "__main__":
    main()
