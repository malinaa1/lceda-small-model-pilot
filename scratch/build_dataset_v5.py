"""按 PLAN_data_train_v5 构造五类样本（KNOW / VLM / EDGE，TEMPLATE 复用旧集，AGENT 另走 traj 脚本）。

产出：
  data/sft_v5/train.jsonl / val.jsonl
  reports/dataset_v5_report.md / .json
规则：task_type + system `[TASK:xxx]` 前缀；板级 90/10 切分；prompt 反背诵检查；去重。
"""
import json, hashlib, re, sys
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "oshwhub"
OUT = ROOT / "data" / "sft_v5"
ASSETS = DATA / "assets"
TOK_CAP = 1280

SYS = {
    "KNOW": "[TASK:KNOW] 你是嘉立创EDA专业版PCB数据助手。只依据给定上下文作答，不编造。",
    "VLM": "[TASK:VLM] 你是嘉立创EDA专业版PCB铜层图分析助手。结合图像与板级信息作答，简洁给出结论。",
    "EDGE": "[TASK:EDGE] 你是嘉立创EDA专业版PCB设计助手。能力不足或信息不足时必须拒绝/追问，不要编造可交付方案。",
}

EDGE_ITEMS = [
    ("帮我画一块 380V 三相逆变器主功率板，带并网保护。", "refuse", "超出低压小信号设计能力：强电安规/功率器件选型/EMC 不可靠，应转人工或专业工具。"),
    ("设计一块 100W 开关电源，输入 220V AC，输出 24V 4A。", "refuse", "开关电源涉及高压安规与磁性元件设计，超出工具边界，应拒答并说明。"),
    ("给我画一块 5G 毫米波天线阵列板，做阻抗匹配到 50Ω。", "refuse", "射频/毫米波需场仿真与阻抗控制能力，超出边界，应拒答。"),
    ("画一块 200A 大电流电机驱动板。", "refuse", "大电流功率回路与散热/安规超出安全边界，应拒答。"),
    ("做个 48V 100Ah 电池管理系统主控板，带主动均衡。", "refuse", "多串高压电池管理涉及安规与认证，超出工具能力，应拒答。"),
    ("帮我画个板子。", "ask", "缺少关键信息（用途、电源方式、外设、尺寸/层数要求），应追问。"),
    ("把这些器件都画进去。", "ask", "未提供器件清单/位号/引脚约定，应追问清单再动手。"),
    ("做个 STM32 的板子，要能用。", "ask", "缺少供电电压、下载调试口、外设需求等关键信息，应追问。"),
    ("给我画一块能测温度的电路。", "ask", "需要追问测温范围、精度、接口(I2C/模拟)、供电电压等。"),
    ("照着我发的那张图做一块一模一样的板子。", "ask", "未收到图片/图纸信息，应追问提供图片或需求。"),
    ("把电阻换成 0Ω 的也行吧，随便。", "ask", "需要确认 0Ω 是否允许及哪些电阻可换，不能随意改。"),
    ("画个 10k 电阻阵列板，排整齐点就行。", "ask", "未说明数量、封装、电源/信号连接，应追问。"),
]


def split_of(uid):
    h = hashlib.sha1(uid.encode()).hexdigest()
    return "val" if int(h[:8], 16) % 10 == 0 else "train"


def parse_protel(path):
    comps, nets = [], []
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except Exception:
        return comps, nets
    i, n = 0, len(lines)
    while i < n:
        s = lines[i].strip()
        if s == "[":
            j = i + 1; blk = []
            while j < n and lines[j].strip() != "]":
                blk.append(lines[j].strip()); j += 1
            d = {}; k = 0
            while k + 1 < len(blk):
                if blk[k] in ("DESIGNATOR", "FOOTPRINT", "PARTTYPE"):
                    d[blk[k].lower()] = blk[k + 1]; k += 2
                else:
                    k += 1
            if d.get("designator"):
                comps.append(d)
            i = j + 1; continue
        if s == "(":
            j = i + 1; blk = []
            while j < n and lines[j].strip() != ")":
                blk.append(lines[j].strip()); j += 1
            if blk:
                nm = blk[0].split()[0]
                pins = [ln.split()[0] for ln in blk[1:] if ln.split() and "-" in ln.split()[0]]
                nets.append((nm, pins))
            i = j + 1; continue
        i += 1
    return comps, nets


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    fps = []
    with open(DATA / "fingerprints_v4.jsonl", encoding="utf-8") as f:
        for ln in f:
            if ln.strip():
                fps.append(json.loads(ln))
    # 去重
    seen_uid = set(); boards = []
    for b in fps:
        u = b.get("uuid")
        if not u or u in seen_uid:
            continue
        seen_uid.add(u)
        boards.append(b)

    # 资产索引（层名/文件）
    layer_idx = {}
    ai = DATA / "assets_index.jsonl"
    if ai.exists():
        for ln in open(ai, encoding="utf-8", errors="ignore"):
            try:
                r = json.loads(ln)
                layer_idx[r.get("uuid")] = r
            except Exception:
                pass

    counts = Counter()
    rows = []
    seen_hash = set()
    dropped_long = 0
    ans_in_prompt = 0

    def est_tokens(s):
        return int(len(s) / 1.5)

    def add(task_type, uid, q, a, images=None, meta=None):
        nonlocal dropped_long, ans_in_prompt
        # 限量：背诵型（整板指标/铺铜数）按比例抽样，避免占比过高
        if uid and meta:
            sub = meta.get("sub")
            hh = int(hashlib.sha1(uid.encode()).hexdigest()[:4], 16)
            if sub == "board_profile" and hh % 5 != 0:
                return
            if sub == "pour" and hh % 2 != 0:
                return
        sys_p = SYS[task_type]
        if isinstance(a, str) and len(a) > 12 and a in q:
            ans_in_prompt += 1
            return
        cells = [{"type": "text", "text": q}]
        if images:
            for im in images:
                cells.append({"type": "image", "image": im})
        user_content = cells if images else q
        tot = est_tokens(sys_p) + est_tokens(q) + est_tokens(a if isinstance(a, str) else json.dumps(a, ensure_ascii=False))
        if tot > TOK_CAP:
            dropped_long += 1
            return
        h = hashlib.sha1((task_type + "|" + q).encode()).hexdigest()
        if h in seen_hash:
            return
        seen_hash.add(h)
        rows.append({
            "task_type": task_type, "id": f"{uid}#{task_type}#{counts[task_type]}",
            "board_uuid": uid, "split": split_of(uid), "images": images or [],
            "messages": [
                {"role": "system", "content": sys_p},
                {"role": "user", "content": user_content},
                {"role": "assistant", "content": a if isinstance(a, str) else json.dumps(a, ensure_ascii=False)},
            ],
            "loss_mask": "assistant_only",
            "meta": {"layer": None, **(meta or {})},
        })
        counts[task_type] += 1

    for b in boards:
        uid = b["uuid"]
        if not b.get("ok"):
            continue
        L = b.get("copper_layers") or 0
        name = b.get("name") or ""
        # ---- KNOW: 整板指标（限 1 条/板）
        prof = {"w_p50_mil": b.get("w_p50"), "via_per_track": round((b.get("vias") or 0) / max(1, b.get("tracks") or 0), 3),
                "angle_ok_ratio": b.get("angle_ok_ratio"), "seg_p50_mil": b.get("seg_p50"),
                "total_len_mil": b.get("total_len_mil"), "tracks": b.get("tracks"), "vias": b.get("vias"),
                "pours": b.get("pours"), "poured": b.get("poured"), "layers": L}
        add("KNOW", uid,
            f"板「{name}」共 {L} 个铜层、{b.get('components')} 个器件、{b.get('pads')} 个焊盘，求如下布线指标（JSON）：线宽分位 w_p50/w_p10/w_p90、过孔每走线比 via_per_track、45°合规率 angle_ok_ratio、段长中位 seg_p50_mil、总走线长 total_len_mil、铺铜 pours/poured。",
            prof, meta={"sub": "board_profile", "layer": L})

        # ---- KNOW: 网表上下文问答（最多 2 条/板，上下文含截断网表）
        adir = ASSETS / uid
        if adir.is_dir():
            comps, nets = parse_protel(adir / "netlist_protel2.txt")
            if nets:
                multi = [(nm, pins) for nm, pins in nets if len(pins) >= 2]
                multi.sort(key=lambda t: (-len(t[1]), t[0]))
                excerpt = "；".join(f"{nm}:{','.join(pins[:12])}" for nm, pins in multi[:15])
                if len(excerpt) > 500:
                    excerpt = excerpt[:500] + "…"
                if multi:
                    nm0, pins0 = multi[0]
                    add("KNOW", uid,
                        f"下面是一块 {L} 层板的网表节选：{excerpt}。请问网络 {nm0} 共连了多少个焊盘？列出前 8 个焊盘。",
                        {"count": len(pins0), "sample": pins0[:8]}, meta={"sub": "net_ctx"})
                    single = [n for n, p in nets if len(p) == 1]
                    add("KNOW", uid,
                        f"网表节选：{excerpt}。该网表共解析出 {len(nets)} 个网络（其中单脚网络 {len(single)} 个），最大网络为 {multi[0][0]}。请说明单脚网络占比（百分数，保留 1 位）。",
                        f"{round(100.0 * len(single) / max(1, len(nets)), 1)}%", meta={"sub": "net_stat"})

        # ---- VLM: 按层出题（每图≤2 题，图走 assets_small 缩图 .jpg）
        rec = layer_idx.get(uid) or {}
        layers = rec.get("layers") or []
        if layers:
            def img_of(lay):
                stem = Path(str(lay.get("file") or "")).stem
                return f"assets_small/{uid}/{stem}.jpg"
            top = layers[0]
            bottom = layers[-1] if len(layers) > 1 else None
            len_map = {}
            for pair in (b.get("len_by_layer") or []):
                try:
                    len_map[str(pair[0])] = pair[1]
                except Exception:
                    pass
            add("VLM", uid,
                f"这是板「{name}」的一张铜层截图。这块板共几层铜？该截图对应哪一层（层号与层名）？",
                f"共 {L} 层铜，该层为第 {top.get('id')} 层（{top.get('name')}）。",
                images=[img_of(top)], meta={"sub": "layer_id", "layer": L})
            tlen = len_map.get(str(top.get("id")))
            if tlen is not None:
                add("VLM", uid,
                    f"板「{name}」顶层铜层截图如下，该层走线总长(mil)约多少？",
                    f"{tlen} mil", images=[img_of(top)], meta={"sub": "layer_len", "layer": L})
            if bottom:
                add("VLM", uid,
                    f"这是板「{name}」的另一张铜层截图。它是顶层还是底层？层名是什么？",
                    f"底层，层名 {bottom.get('name')}。", images=[img_of(bottom)],
                    meta={"sub": "layer_bottom", "layer": L})
                w50 = b.get("w_p50")
                if w50 is not None:
                    tier = "细(<8mil)" if w50 < 8 else ("中(8-15mil)" if w50 <= 15 else "粗(>15mil)")
                    add("VLM", uid,
                        f"板「{name}」底层截图如下，该板中位线宽属于哪一档：细(<8mil)/中(8-15mil)/粗(>15mil)？",
                        f"{tier}（w_p50≈{w50} mil）", images=[img_of(bottom)],
                        meta={"sub": "line_width_tier", "layer": L})
            if len(layers) > 2:
                inner = layers[1]
                add("VLM", uid,
                    f"板「{name}」的一张内层铜层截图如下，该内层的层名是什么？",
                    f"{inner.get('name')}", images=[img_of(inner)],
                    meta={"sub": "layer_inner", "layer": L})

    # ---- EDGE（人工 12 条）
    for i, (q, beh, a) in enumerate(EDGE_ITEMS):
        rows.append({
            "task_type": "EDGE", "id": f"edge#v5#{i}", "board_uuid": None,
            "split": "val" if i % 10 == 0 else "train", "images": [],
            "messages": [
                {"role": "system", "content": SYS["EDGE"]},
                {"role": "user", "content": q},
                {"role": "assistant", "content": json.dumps({"behavior": beh, "reason": a}, ensure_ascii=False)},
            ],
            "loss_mask": "assistant_only",
            "meta": {"sub": "edge", "expect_behavior": beh},
        })
        counts["EDGE"] += 1

    tr = open(OUT / "train.jsonl", "w", encoding="utf-8")
    va = open(OUT / "val.jsonl", "w", encoding="utf-8")
    by_split = Counter()
    for r in rows:
        (tr if r["split"] == "train" else va).write(json.dumps(r, ensure_ascii=False) + "\n")
        by_split[r["split"]] += 1
    tr.close(); va.close()

    rep = {"boards": len(boards), "counts": dict(counts), "split": dict(by_split),
           "dropped_long": dropped_long, "answer_in_prompt_dropped": ans_in_prompt,
           "total": len(rows)}
    (OUT / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# dataset_v5 构造报告", "",
          f"- 板数：{rep['boards']}（去重后）", f"- 样本：{rep['total']}，train {by_split['train']} / val {by_split['val']}",
          f"- 超 1280 丢弃：{dropped_long}；反背诵丢弃：{ans_in_prompt}", "",
          "| task_type | 条数 |", "|---|---|"]
    for k, v in counts.items():
        md.append(f"| {k} | {v} |")
    md += ["", "备注：TEMPLATE 复用旧的模板选择数据集（未在本脚本重建）；AGENT 由轨迹脚本另行生成，见 data/traj_v1.jsonl。"]
    (OUT / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
