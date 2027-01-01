"""mix_v4 训练混合包生成（P0-4 配方骨架；真机 DRAW 轨迹就绪后一条命令出包）。

配方（docs/STRATEGY_E2E_DRAWING_20270101.md P0-4）：
  - 底料 = data/pcb_mix_4b_v3/{train,val}.jsonl（已含清洗后的 KNOW / TOOL / 模板 / AGENT）。
  - 新增 [TASK:DRAW] 绘制轨迹 = data/draw_traj*.jsonl（build_draw_traj.py 产出，按 split 字段分流）。
  - 比例硬约束：DRAW ≥45%、KNOW ≤30%、TOOL ≤10%（其余 OTHER 补齐到 100%）。
      * 以 DRAW 实得条数 d 定总预算 T=floor(d/0.45)；KNOW≤floor(T*0.30)、TOOL≤floor(T*0.10)，
        其余名额给 OTHER；池子不够时只缩不超 → DRAW 占比只会更高。
  - 隔离硬断言：DRAW 行系统提示词必须以 [TASK:DRAW] 开头，且非 system 消息不得出现任何
    [TASK:...] 标记；非 DRAW 行不得出现 [TASK:DRAW]。
  - 入训硬闸（validate_draw_record）：meta.passed=True、无 quarantine、无 failed_actions、
    readback_ok=True、tokens≤1280、末段/整板 DRC ok_effective=True（非末段 DRC 必须 skipped）、
    最后一条 assistant 为 FINAL 且 netlist_ok=True；id 去重；uuid 不得撞 holdout 锁定集。
  - 全量 CPU encode_sample 预检（与 mix_v3 同参 max_len=1280）：DRAW 行 0 跳过，其它行照旧剔除并计数。

用法：
  # 预演（不写混合包，只落 reports/prep_4b_mix_v4_plan.json）
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\prep_4b_mix_v4.py --plan-only
  # 真实出包（需要 data/draw_traj.jsonl 已有合格样本）
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\prep_4b_mix_v4.py
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

BASE_DIR = ROOT / "data/pcb_mix_4b_v3"
OUT_DIR = ROOT / "data/pcb_mix_4b_v4"
DRAW_FILES = "data/draw_traj.jsonl"
BASE_MODEL = r"D:\MOD\text\artifacts\base_model_v4"
MAX_LEN = 1280

DRAW_MIN = 0.45
KNOW_MAX = 0.30
TOOL_MAX = 0.10
RNG_SEED = 20270103
TASK_MARKERS = ("[TASK:DRAW]", "[TASK:AGENT]", "[TASK:KNOW]", "[TASK:TOOL]", "[TASK:TEMPLATE]",
                "[TASK:AGENT_KB]", "[TASK:PCB_AGENT]", "[TASK:PCB_LAYOUT]", "[TASK:EDGE]")


def read_jsonl(p) -> list[dict]:
    p = Path(p)
    if not p.exists():
        return []
    out = []
    for ln in p.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            out.append(json.loads(ln))
    return out


def categorize_row(row: dict) -> str:
    """训练行分桶：DRAW / TOOL / KNOW / OTHER。DRAW 只认 [TASK:DRAW] 系统提示词或 task_type=DRAW。"""
    tt = str(row.get("task_type") or "").upper()
    src = str(row.get("_src") or "")
    msgs = row.get("messages") or []
    sys0 = str(msgs[0].get("content") or "") if msgs and isinstance(msgs[0], dict) else ""
    if tt == "DRAW" or sys0.startswith("[TASK:DRAW]"):
        return "DRAW"
    if tt == "TOOL" or src.startswith("tool_traj"):
        return "TOOL"
    if tt in ("KNOW", "BOARD_QA"):
        return "KNOW"
    return "OTHER"


def validate_draw_record(rec: dict, max_len: int = MAX_LEN) -> tuple[bool, str]:
    """DRAW 样本入训硬闸。返回 (ok, reason)。"""
    if not isinstance(rec, dict):
        return False, "not_dict"
    if rec.get("task_type") != "DRAW":
        return False, "task_type"
    msgs = rec.get("messages") or []
    if len(msgs) < 4 or msgs[0].get("role") != "system":
        return False, "messages_shape"
    if not str(msgs[0].get("content") or "").startswith("[TASK:DRAW]"):
        return False, "system_prefix"
    for m in msgs[1:]:
        c = str(m.get("content") or "")
        for mk in TASK_MARKERS:
            if mk in c:
                return False, f"marker_in_tail:{mk}"
    meta = rec.get("meta") or {}
    if meta.get("quarantine_reason"):
        return False, "quarantined"
    if meta.get("passed") is not True:
        return False, "meta_not_passed"
    if meta.get("failed_actions"):
        return False, "failed_actions"
    if meta.get("readback_ok") is not True:
        return False, "readback_not_ok"
    tok = meta.get("tokens")
    if not isinstance(tok, int) or tok <= 0 or tok > int(max_len):
        return False, "tokens_over_budget"
    drc = meta.get("drc") or {}
    is_final = meta.get("kind") == "full" or meta.get("is_final") is True
    if is_final:
        if drc.get("ok_effective") is not True:
            return False, "drc_not_effective"
    else:
        if drc.get("skipped") is not True:
            return False, "partial_segment_drc_unexpected"
    last = msgs[-1]
    if last.get("role") != "assistant" or not str(last.get("content") or "").startswith("FINAL: "):
        return False, "final_line"
    try:
        fin = json.loads(str(last["content"])[len("FINAL: "):])
    except Exception:  # noqa: BLE001
        return False, "final_json"
    if fin.get("netlist_ok") is not True:
        return False, "final_netlist_not_ok"
    if not str(rec.get("id") or "").strip():
        return False, "missing_id"
    return True, "ok"


def allocate_budget(n_draw: int, pool_know: int, pool_tool: int, pool_other: int,
                    draw_min: float = DRAW_MIN, know_max: float = KNOW_MAX, tool_max: float = TOOL_MAX,
                    max_total: int | None = None) -> dict:
    """DRAW 条数 d 固定 → 总预算 T=floor(d/draw_min)，再按上限从三个池子取数。"""
    n_draw = max(0, int(n_draw))
    if n_draw <= 0:
        return {"total": 0, "draw": 0, "know": 0, "tool": 0, "other": 0}
    total_target = int(math.floor(n_draw / draw_min + 1e-9)) if draw_min > 0 else n_draw
    if max_total is not None:
        total_target = max(n_draw, min(total_target, int(max_total)))
    rem = max(0, total_target - n_draw)              # 留给非 DRAW 的名额
    know = min(max(0, int(pool_know)), int(total_target * know_max + 1e-9), rem)
    tool = min(max(0, int(pool_tool)), int(total_target * tool_max + 1e-9), rem - know)
    other = min(max(0, int(pool_other)), rem - know - tool)
    total = n_draw + know + tool + other
    return {"total": total, "draw": n_draw, "know": know, "tool": tool, "other": other}


def build_mix(base_train: list[dict], draw_candidates: list[dict], rng: random.Random,
              max_total: int | None = None, forbid_uuids: set[str] | None = None,
              max_len: int = MAX_LEN) -> tuple[list[dict], dict]:
    """返回 (混合后的训练行, 统计)。纯函数：不碰文件、不加载模型。"""
    forbid_uuids = forbid_uuids or set()
    pools: dict[str, list[dict]] = {"KNOW": [], "TOOL": [], "OTHER": []}
    base_draw: list[dict] = []
    for r in base_train:
        if categorize_row(r) == "DRAW":
            base_draw.append(r)
        else:
            pools[categorize_row(r)].append(r)

    valid, rejected, seen = [], [], set()
    for rec in base_draw + list(draw_candidates):
        ok, why = validate_draw_record(rec, max_len=max_len)
        if not ok:
            rejected.append({"id": (rec or {}).get("id") if isinstance(rec, dict) else None, "why": why})
            continue
        rid = rec.get("id")
        if rid in seen:
            rejected.append({"id": rid, "why": "dup_id"})
            continue
        if rec.get("board_uuid") and rec["board_uuid"] in forbid_uuids:
            rejected.append({"id": rid, "why": "forbidden_uuid"})
            continue
        seen.add(rid)
        valid.append(rec)

    budget = allocate_budget(len(valid), len(pools["KNOW"]), len(pools["TOOL"]), len(pools["OTHER"]),
                             max_total=max_total)
    know = rng.sample(pools["KNOW"], budget["know"]) if budget["know"] else []
    tool = rng.sample(pools["TOOL"], budget["tool"]) if budget["tool"] else []
    other = rng.sample(pools["OTHER"], budget["other"]) if budget["other"] else []
    rows = valid + know + tool + other
    rng.shuffle(rows)

    if budget["total"] > 0:
        assert budget["draw"] / budget["total"] >= DRAW_MIN - 1e-9, budget
        assert budget["know"] / budget["total"] <= KNOW_MAX + 1e-9, budget
        assert budget["tool"] / budget["total"] <= TOOL_MAX + 1e-9, budget
    for r in rows:
        cat = categorize_row(r)
        if cat == "DRAW":
            assert str(r["messages"][0]["content"]).startswith("[TASK:DRAW]")
            assert r.get("task_type") == "DRAW" or "[TASK:DRAW]" in str(r["messages"][0]["content"])
        else:
            assert "[TASK:DRAW]" not in str(r["messages"][0].get("content") or ""), "DRAW marker leaked into non-DRAW row"

    by_cat = Counter(categorize_row(r) for r in rows)
    stats = {
        "budget": budget,
        "pools": {"know": len(pools["KNOW"]), "tool": len(pools["TOOL"]), "other": len(pools["OTHER"]),
                  "base_draw": len(base_draw), "draw_candidates": len(draw_candidates)},
        "draw_valid": len(valid), "draw_rejected": len(rejected), "rejected_sample": rejected[:30],
        "rejected_reasons": dict(Counter(x["why"] for x in rejected).most_common()),
        "result_counts": dict(by_cat),
        "result_ratios": {k: round(v / len(rows), 4) for k, v in by_cat.items()} if rows else {},
        "draw_kinds": dict(Counter(str((r.get("meta") or {}).get("kind")) for r in valid)),
        "draw_templates": dict(Counter(str((r.get("meta") or {}).get("template")) for r in valid)),
        "draw_styles": dict(Counter(str((r.get("meta") or {}).get("style")) for r in valid)),
    }
    return rows, stats


def collect_forbid_uuids() -> set[str]:
    forbid: set[str] = set()
    h48 = ROOT / "eval/holdout_layered_48.json"
    if h48.exists():
        for it in json.loads(h48.read_text(encoding="utf-8")).get("items", []):
            if it.get("uuid"):
                forbid.add(it["uuid"])
    h_old = ROOT / "eval/holdout.json"
    if h_old.exists():
        for it in json.loads(h_old.read_text(encoding="utf-8")).get("items", []):
            if it.get("uuid"):
                forbid.add(it["uuid"])
    for rel in ("data/pcb_mix_4b_v2/val.jsonl", "data/pcb_mix_4b_v3/val.jsonl"):
        for r in read_jsonl(ROOT / rel):
            if r.get("uuid"):
                forbid.add(r["uuid"])
    return forbid


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-dir", default=str(BASE_DIR))
    ap.add_argument("--draw-files", default=DRAW_FILES, help="逗号分隔；不存在则按 0 条处理")
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--max-total", type=int, default=None)
    ap.add_argument("--plan-only", action="store_true", help="只落预演计划，不写混合包、不载 processor")
    ap.add_argument("--plan-out", default=str(ROOT / "reports/prep_4b_mix_v4_plan.json"))
    ap.add_argument("--skip-precheck", action="store_true")
    args = ap.parse_args(argv)

    base_train = read_jsonl(Path(args.base_dir) / "train.jsonl")
    base_val = read_jsonl(Path(args.base_dir) / "val.jsonl")
    if not base_train:
        print(f"[mix_v4] 底料为空：{args.base_dir}/train.jsonl 不存在或为空", flush=True)
        return 2

    draw_train, draw_val = [], []
    for f in [x.strip() for x in args.draw_files.split(",") if x.strip()]:
        for rec in read_jsonl(ROOT / f if not Path(f).is_absolute() else Path(f)):
            if rec.get("split") == "val":
                draw_val.append(rec)
            else:
                draw_train.append(rec)

    forbid = collect_forbid_uuids()
    rng = random.Random(RNG_SEED)
    rows, stats = build_mix(base_train, draw_train, rng, max_total=args.max_total, forbid_uuids=forbid)
    print(f"[mix_v4] base={len(base_train)} draw_candidates={len(draw_train)} -> "
          f"train mix={len(rows)} ratios={stats['result_ratios']} rejected={stats['rejected_reasons']}", flush=True)

    plan = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "plan-only" if args.plan_only else "build",
        "base_dir": str(args.base_dir), "draw_files": args.draw_files,
        "forbid_uuids": len(forbid), "stats": stats,
    }
    plan_p = Path(args.plan_out)
    plan_p.parent.mkdir(parents=True, exist_ok=True)
    plan_p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[mix_v4] plan -> {plan_p}", flush=True)

    if args.plan_only:
        return 0
    if stats["draw_valid"] <= 0:
        print("[mix_v4] 没有任何合格 DRAW 样本（data/draw_traj.jsonl 未就绪）；已写预演计划，未出包。", flush=True)
        return 3

    val_rows = base_val + [r for r in draw_val if validate_draw_record(r)[0]]
    rows_shuffled = list(rows)
    rng.shuffle(rows_shuffled)
    rng.shuffle(val_rows)

    from transformers import AutoProcessor
    from train_qwen3vl4b_qlora import encode_sample

    print("[mix_v4] loading processor for CPU encode_sample precheck ...", flush=True)
    proc = AutoProcessor.from_pretrained(BASE_MODEL, trust_remote_code=True)

    def precheck(rs, label):
        kept, skipped, lens = [], 0, []
        for i, r in enumerate(rs):
            res = encode_sample(proc, r["messages"], MAX_LEN)
            if res is None:
                skipped += 1
                if categorize_row(r) == "DRAW":
                    raise AssertionError(f"[mix_v4] DRAW 样本超预算/编码失败进入跳过：{r.get('id')}")
                continue
            lens.append(int(res[0].shape[1]))
            kept.append(r)
            if (i + 1) % 400 == 0:
                print(f"[mix_v4] {label} precheck {i+1}/{len(rs)} skipped={skipped}", flush=True)
        return kept, skipped, lens

    train_ok, skip_tr, lens_tr = precheck(rows_shuffled, "train")
    val_ok, skip_va, lens_va = precheck(val_rows, "val")
    # 泄漏断言只针对 DRAW 行：forbid 集合为防 DRAW 误用 holdout 板而包含 v2/v3 val 的 uuid，
    # 底料 val 行自身必然在集合里（v3 包内 BOARD_QA 的 train/val 共享个别板 uuid 也是既有事实），
    # 对底料逐行断言恒假、与配方无关。DRAW 行（模板板）board_uuid 为空时天然不泄漏。
    for r in train_ok + val_ok:
        if categorize_row(r) == "DRAW":
            assert str(r["messages"][0]["content"]).startswith("[TASK:DRAW]")
            for key in ("uuid", "board_uuid"):
                if r.get(key):
                    assert r[key] not in forbid, f"DRAW holdout uuid leaked: {r[key]}"

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    final_counts = dict(Counter(categorize_row(r) for r in train_ok))
    meta = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "trainCount": len(train_ok), "valCount": len(val_ok),
        "skippedTrain": skip_tr, "skippedVal": skip_va,
        "tokenLenMaxTrain": max(lens_tr) if lens_tr else None,
        "tokenLenP90Train": sorted(lens_tr)[int(len(lens_tr) * 0.9)] if lens_tr else None,
        "trainDist": final_counts,
        "trainRatios": {k: round(v / max(1, len(train_ok)), 4) for k, v in final_counts.items()},
        "valDist": dict(Counter(categorize_row(r) for r in val_ok)),
        "drawStats": stats,
        "forbidHoldoutUuidsCount": len(forbid),
    }
    if len(train_ok) > 0:
        assert final_counts.get("DRAW", 0) / len(train_ok) >= DRAW_MIN - 1e-9, final_counts
        assert final_counts.get("KNOW", 0) / len(train_ok) <= KNOW_MAX + 1e-9, final_counts
        assert final_counts.get("TOOL", 0) / len(train_ok) <= TOOL_MAX + 1e-9, final_counts
    (out_dir / "train.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in train_ok) + "\n", encoding="utf-8")
    (out_dir / "val.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in val_ok) + "\n", encoding="utf-8")
    (out_dir / "mix_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "reports/prep_4b_mix_v4_done.json").write_text(json.dumps({"ok": True, **meta}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
