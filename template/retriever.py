"""模板检索器：把一句自然语言需求映射到库里的模板候选。

设计意图（2026-12-29 定）：
    实测证明未训练 4B/3B 底座在 holdout 上 schema=0.0，让它"从零设计电路"不现实。
    但它可以做一件简单得多的事：**从 3 个候选里挑一个**。
    所以检索器负责把候选缩到 top-k，模型只输出 {"template": id, "params": {...}}。

本文件是**纯确定性的**：不调模型、不连 EDA。规则特征来自模板自身（bom/nets/name），
不是硬编码的模板清单，新增模板自动获得特征。

用法：
    python template/retriever.py "做一个5V转3.3V带LED指示的稳压"
    python template/retriever.py --bench     # 用 holdout 的 12 道生成题测 top-1 命中率
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "template" / "library"

# 需求侧的词表：命中即给该特征加分
FEATURE_WORDS = {
    "ldo": ["ldo", "稳压", "降压", "ams1117", "线性稳压", "3.3v", "2.5v", "1.8v"],
    "cascade": ["级联", "两级", "两路稳压", "串联稳压", "→", "到", "再降"],
    "divider": ["分压", "采样", "抽头", "取样", "电压检测", "adc"],
    "rc": ["rc", "低通", "滤波", "延时", "rc 滤波", "去耦"],
    "led": ["led", "指示灯", "灯", "发光"],
    "diode": ["二极管", "或门", "钳位", "1n4148", "反接", "保护"],
    "dual": ["双路", "双通道", "两路", "两个"],
    "triple": ["三级", "三路", "三通道", "三个"],
    "module": ["完整", "模块", "整板", "最小系统"],
}

# 模板侧特征：从 bom/nets 自动推导，新模板无需改代码
LCSC_LDO = "C5205141"
LCSC_LED = "C2286"
LCSC_DIODE = "C129869"


def template_features(t: dict) -> set[str]:
    feats: set[str] = set()
    lcscs = [b["lcsc"] for b in t["bom"]]
    n_ldo = lcscs.count(LCSC_LDO)
    n_led = lcscs.count(LCSC_LED)
    n_diode = lcscs.count(LCSC_DIODE)
    nets = set(t["nets"])

    if n_ldo:
        feats.add("ldo")
    if n_ldo >= 2:
        feats.add("cascade")
    if n_led:
        feats.add("led")
    if n_led >= 2:
        feats.add("dual")
    if n_diode:
        feats.add("diode")
    if any(n.startswith("TAP") or n in {"VADC", "CH1", "CH2", "VADC_F"} for n in nets):
        feats.add("divider")
    if any(n in {"N1", "N2", "N3", "DELAY"} for n in nets):
        feats.add("rc")
    if len(t["bom"]) >= 10 or len(nets) >= 6:
        feats.add("module")
    return feats


def load_library() -> list[dict]:
    """加载模板并合并 aliases.json 里的人工语义别名（extract 重跑不会丢掉它们）。"""
    overlay: dict[str, list[str]] = {}
    ap = LIB.parent / "aliases.json"
    if ap.exists():
        raw = json.loads(ap.read_text(encoding="utf-8"))
        overlay = {k: v for k, v in raw.items() if not k.startswith("_")}
    out = []
    for p in sorted(LIB.glob("*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        t["_features"] = template_features(t)
        extra = overlay.get(t["id"], [])
        t["aliases"] = list(dict.fromkeys([*t.get("aliases", []), *extra]))
        out.append(t)
    return out


def _norm(s: str) -> str:
    return s.lower().replace(" ", "")


def score(instruction: str, t: dict) -> tuple[float, list[str]]:
    """打分规则（可解释，每分都带理由，便于排查误命中）。"""
    text = _norm(instruction)
    s = 0.0
    why: list[str] = []

    for feat, words in FEATURE_WORDS.items():
        hit = any(_norm(w) in text for w in words)
        if not hit:
            continue
        if feat in t["_features"]:
            s += 3.0
            why.append(f"+3 命中特征 {feat}")
        else:
            # 需求提到了该特征但模板没有 → 轻微扣分，避免误选
            s -= 1.0
            why.append(f"-1 需求要 {feat} 但模板没有")

    # 名称/别名直接命中
    for alias in [t["name"], *t.get("aliases", []), t["id"]]:
        a = _norm(alias)
        if len(a) >= 2 and a in text:
            s += 4.0
            why.append(f"+4 名称命中「{alias}」")

    # 网名命中（如需求里直接写了 V3V3）
    net_hit = [n for n in t["nets"] if _norm(n) in text and len(n) >= 3]
    if net_hit:
        s += 1.0 * len(net_hit)
        why.append(f"+{len(net_hit)} 网名命中 {net_hit}")

    # 器件数量接近（需求里的数字 vs 模板器件数）
    for m in re.finditer(r"(\d+)\s*(?:个|颗|只)?\s*(?:电阻|电容|二极管|led|器件|元件)", text):
        n = int(m.group(1))
        if abs(n - len(t["bom"])) <= 2:
            s += 1.0
            why.append(f"+1 器件数接近（需求{n} vs 模板{len(t['bom'])}）")
        break

    return s, why


def retrieve(instruction: str, top_k: int = 3, lib: list[dict] | None = None) -> list[dict]:
    lib = lib or load_library()
    ranked = []
    for t in lib:
        sc, why = score(instruction, t)
        ranked.append({
            "id": t["id"],
            "name": t["name"],
            "level": t["level"],
            "score": round(sc, 2),
            "why": why,
            "bom_n": len(t["bom"]),
            "nets_n": len(t["nets"]),
            "placeable": t.get("verified", {}).get("placeable", None),
        })
    ranked.sort(key=lambda r: (-r["score"], r["id"]))
    return ranked[:top_k]


def bench() -> int:
    """bench 必须把「库缺失」和「检索错误」分开算，否则两个完全不同的问题会混成一个低分。

    holdout 是**目标宇宙**（12 道生成题对应 12 个理想模板），模板库是**当前能力**。
    want 不在库里 = 待建模板（coverage gap），不是检索失败；只有 want 在库里却没排到前面，
    才是检索器的问题。
    """
    data = json.loads((ROOT / "eval" / "holdout_tasks.json").read_text(encoding="utf-8"))
    tasks = [t for t in data["tasks"] if t.get("expect_behavior", "generate") == "generate"]
    lib = load_library()
    lib_ids = {t["id"] for t in lib}
    hit1 = hit3 = 0
    covered = 0
    gaps: list[str] = []
    for t in tasks:
        cands = retrieve(t["instruction"], top_k=3, lib=lib)
        ids = [c["id"] for c in cands]
        want = t.get("expect_template")
        if want not in lib_ids:
            gaps.append(f"{t['id']} → {want}")
            print(f"○ {t['id']:<32} want={want:<28} 库未覆盖（待建模板）", flush=True)
            continue
        covered += 1
        h1 = want == ids[0]
        h3 = want in ids
        hit1 += h1
        hit3 += h3
        flag = "✓" if h1 else ("△top3" if h3 else "✗")
        print(f"{flag} {t['id']:<32} want={want:<28} got={ids}", flush=True)

    n = len(tasks)
    print(f"\n{'='*70}", flush=True)
    print(f"库覆盖率   {covered}/{n} = {covered/n:.1%}   ← 缺 {len(gaps)} 个模板（P3 待建清单）", flush=True)
    for g in gaps:
        print(f"   缺 {g}", flush=True)
    if covered:
        print(f"覆盖题 top-1 命中 {hit1}/{covered} = {hit1/covered:.1%}", flush=True)
        print(f"覆盖题 top-3 命中 {hit3}/{covered} = {hit3/covered:.1%}", flush=True)
    return 0 if covered and hit3 == covered else 1


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?", default=None)
    ap.add_argument("--bench", action="store_true")
    ap.add_argument("--top-k", type=int, default=3)
    args = ap.parse_args()

    if args.bench:
        return bench()
    if not args.query:
        ap.print_help()
        return 2
    for i, c in enumerate(retrieve(args.query, args.top_k), 1):
        print(f"{i}. {c['id']:<30} {c['score']:>6} 分  {c['name']}  ({c['level']}, "
              f"{c['bom_n']}器件/{c['nets_n']}网, 可落图={c['placeable']})")
        for w in c["why"]:
            print(f"      {w}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
