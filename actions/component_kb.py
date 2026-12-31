"""离线器件知识库查询：search_component / get_component_spec。

数据来自 data/comp_kb（由 tools/build_comp_kb.py 生成；手册依据记录在卡片 sources 中）。
纯本地文件读取，不联网、不依赖 EDA 会话，可在 AGENT 闭环中作为只读工具调用。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
KB_DIR = ROOT / "data" / "comp_kb"


def _index() -> list[dict[str, Any]]:
    p = KB_DIR / "index.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def _families() -> dict[str, Any]:
    p = KB_DIR / "families.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def load_card(lcsc: str) -> dict[str, Any] | None:
    p = KB_DIR / f"{lcsc.strip().upper()}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def _match_families(q: str) -> list[dict[str, Any]]:
    fams = _families()
    alias = {
        "resistor": ["电阻", "分压", "限流", "上拉", "下拉", "resistor"],
        "capacitor": ["电容", "去耦", "旁路", "滤波", "capacitor"],
        "led": ["发光二极管", "指示灯", "led"],
        "diode": ["二极管", "防反", "钳位", "续流", "diode"],
        "ldo": ["稳压", "ldo", "线性电源", "ams1117", "rt9013"],
        "charger": ["充电", "tp4056", "锂电", "18650"],
        "power": ["电源", "供电", "去耦", "设计规则"],
        "dcdc": ["dcdc", "dc-dc", "buck", "降压", "mt2492", "开关电源", "buck降压"],
        "comparator": ["比较器", "lm393", "开集电极", "窗口检测"],
        "mosfet": ["mos", "mosfet", "防反接", "ao3401", "pmos", "场效应管", "p沟道"],
        "transistor": ["三极管", "npn", "s8050", "低边驱动", "bjt", "基极"],
        "usb_uart": ["usb", "串口", "ch340", "uart", "type-c", "typec", "cc1", "cc2"],
    }
    out = []
    ql = q.lower()
    for key, f in fams.items():
        words = alias.get(key, [key])
        if any(w in ql for w in words):
            out.append({"topic": f"family:{key}", "name": f["name"], "rules": f["rules"]})
    return out


def search_component(arguments: dict[str, Any]) -> dict[str, Any]:
    q = str(arguments.get("query") or arguments.get("keyword") or "").strip()
    if not q:
        return {"ok": False, "value": None, "error": {"code": "BAD_ARGS", "message": "search_component 需要 query"}}
    limit = int(arguments.get("limit", 5) or 5)
    tokens = [t for t in q.lower().replace("，", " ").replace(",", " ").split() if t]
    scored = []
    for row in _index():
        full = load_card(row["lcsc"]) or {}
        hay = " ".join([
            row.get("lcsc", ""), row.get("name", ""), row.get("category", ""),
            row.get("value", ""), row.get("footprint", ""), row.get("description", ""),
            " ".join(full.get("template_values") or []),
        ]).lower()
        score = 0
        if q.upper() == row.get("lcsc", "").upper():
            score += 1000
        if q.lower() in row.get("name", "").lower():
            score += 100
        for t in tokens:
            if t in hay:
                score += 10
        if score > 0:
            scored.append((score, row))
    scored.sort(key=lambda x: (-x[0], x[1]["lcsc"]))
    items = [r for _, r in scored[:limit]]
    fams = _match_families(q)
    return {
        "ok": True,
        "value": {"query": q, "count": len(items), "items": items, "families": fams[:3]},
        "error": None,
    }


def compact_card(card: dict[str, Any]) -> dict[str, Any]:
    """精简手册卡（~450-700 字符），防止工具返回吃爆 1280 token 上下文。"""
    pins = card.get("pins") or {}
    pin_brief = {str(k): (v.get("name", "") if isinstance(v, dict) else str(v)) for k, v in pins.items()}
    ext = [{"role": e.get("role", ""), "value": e.get("value", "")} for e in (card.get("external_components") or [])[:4]]
    rules = [str(r)[:90] for r in (card.get("design_rules") or [])[:4]]
    mistakes = [str(r)[:90] for r in (card.get("common_mistakes") or [])[:2]]
    out = {
        "lcsc": card.get("lcsc"),
        "name": card.get("name"),
        "category": card.get("category"),
        "footprint": card.get("footprint") or card.get("package"),
        "pins": pin_brief,
    }
    if ext:
        out["external"] = ext
    if rules:
        out["rules"] = rules
    if mistakes:
        out["mistakes"] = mistakes
    return out


def get_component_spec(arguments: dict[str, Any]) -> dict[str, Any]:
    key = str(arguments.get("lcsc") or arguments.get("part") or "").strip()
    if not key:
        return {"ok": False, "value": None, "error": {"code": "BAD_ARGS", "message": "get_component_spec 需要 lcsc（如 C5205141）"}}
    full = bool(arguments.get("full"))
    if key.lower().startswith("family:"):
        fams = _families()
        k = key.split(":", 1)[1]
        if k in fams:
            return {"ok": True, "value": {"topic": key, **fams[k]}, "error": None}
    card = load_card(key)
    if card:
        return {"ok": True, "value": card if full else compact_card(card), "error": None}
    # 不是料号时给搜索建议
    sug = search_component({"query": key, "limit": 5})
    return {
        "ok": False,
        "value": {"suggestions": (sug.get("value") or {}).get("items", []),
                  "families": (sug.get("value") or {}).get("families", [])},
        "error": {"code": "NOT_FOUND", "message": f"本地知识库没有 {key}；可先 search_component 查候选"},
    }


def render_card_brief(lcsc: str, max_chars: int = 420) -> str:
    """生成给模型 prompt 用的精简卡片（引脚 + 关键参数 + 典型外围）。"""
    card = load_card(lcsc)
    if not card:
        return ""
    parts = [f"[{lcsc}] {card['name']}（{card.get('category','')}，{card.get('footprint','')}）"]
    pins = card.get("pins") or {}
    if pins:
        parts.append("引脚:" + "；".join(f"{k}={v.get('name','')}" for k, v in pins.items()))
    ext = card.get("external_components") or []
    if ext:
        parts.append("外围:" + "；".join(f"{e.get('role')}:{e.get('value')}({e.get('note','')})" for e in ext))
    rules = (card.get("design_rules") or []) + (card.get("common_mistakes") or [])
    if rules:
        parts.append("要点:" + "；".join(rules[:3]))
    s = " | ".join(parts)
    return s[:max_chars]


def handle(action: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if action == "search_component":
        return search_component(arguments)
    if action == "get_component_spec":
        return get_component_spec(arguments)
    return {"ok": False, "value": None, "error": {"code": "UNKNOWN_ACTION", "message": action}}
