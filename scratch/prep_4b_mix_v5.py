"""mix_v5 训练混合包生成：不缩底料 + 契约对齐（WFMT 单轮 netlist 样本）。

2027-01-02 复盘修订（相对 mix_v4 配方）：
  - **底料一行不砍**：底料 = data/pcb_mix_4b_v3 全量 2175 行（KNOW 1014 / TOOL 600 / OTHER 561）。
    教训：v4 的 allocate_budget 用 T=floor(d/0.45) 由 DRAW 条数倒推总预算，179 条 DRAW 把总量压到
    397 行（v3 的 18%），KNOW 119 条 → 内部 48 题 28→23、cleanHoldout 16/35→12/35。
    在 DRAW 只有 179 条时，「DRAW≥45% 行占比」只能靠砍底料实现，已被证伪；v5 不设该硬门槛，
    改为报告行占比与 token 占比。
  - **新增 WFMT**（data/wformat_traj.jsonl，build_wformat_rows.py 产出）：与 harness v3 的 W 题同构的
    单轮样本（同一 SYS 提示词、同一提交格式、答案 = 单个 JSON {id,behavior,actions,netlist}）。
    教训：v4 的 DRAW 行 assistant 从未输出过 netlist 映射，W 题里 netlist 字段缺失/错乱。
  - **DRAW** 仍走 validate_draw_record 硬闸（passed/readback/DRC/≤1280/末条 FINAL netlist_ok）。
  - 硬断言：DRAW 行系统提示词以 [TASK:DRAW] 开头；WFMT 行系统提示词 == harness SYS；非本类行不得
    带 [TASK:DRAW]；DRAW/WFMT 的 uuid/board_uuid 不得撞 holdout 锁定集；DRAW/WFMT 预检 0 跳过。
  - val = v3 val(72) + 合格 DRAW val(18)。

用法：
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\prep_4b_mix_v5.py --plan-only
  D:\\MOD\\text\\.venv\\Scripts\\python.exe scratch\\prep_4b_mix_v5.py
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
for p in (str(ROOT), str(ROOT / "scratch")):
    if p not in sys.path:
        sys.path.insert(0, p)

from prep_4b_mix_v4 import (  # noqa: E402
    read_jsonl, validate_draw_record, collect_forbid_uuids, TASK_MARKERS,
)

BASE_DIR = ROOT / "data/pcb_mix_4b_v3"
OUT_DIR = ROOT / "data/pcb_mix_4b_v5"
DRAW_FILES = "data/draw_traj.jsonl"
WFMT_FILES = "data/wformat_traj.jsonl"
BASE_MODEL = r"D:\MOD\text\artifacts\base_model_v4"
MAX_LEN = 1280
RNG_SEED = 20270104

# 与 scratch/eval_harness_v3_4b.py / build_wformat_rows.py 的 SYS 逐字一致
SYS_W = ("你是嘉立创EDA专业版电路设计助手。只依据题面给的需求与器件清单作答，"
         "按题面要求只输出一个 JSON 对象，不要输出其它文字。")


def categorize_row(row: dict) -> str:
    """训练行分桶：DRAW / WFMT / TOOL / KNOW / OTHER。"""
    tt = str(row.get("task_type") or "").upper()
    msgs = row.get("messages") or []
    sys0 = str(msgs[0].get("content") or "") if msgs and isinstance(msgs[0], dict) else ""
    if tt == "DRAW" or sys0.startswith("[TASK:DRAW]"):
        return "DRAW"
    if tt == "WFMT" or sys0 == SYS_W:
        return "WFMT"
    if tt == "TOOL" or str(row.get("_src") or "").startswith("tool_traj"):
        return "TOOL"
    if tt in ("KNOW", "BOARD_QA"):
        return "KNOW"
    return "OTHER"


def validate_wfmt_row(rec: dict, max_len: int = MAX_LEN) -> tuple[bool, str]:
    """WFMT 契约对齐样本硬闸。"""
    if not isinstance(rec, dict):
        return False, "not_dict"
    if rec.get("task_type") != "WFMT":
        return False, "task_type"
    msgs = rec.get("messages") or []
    if len(msgs) != 3 or [m.get("role") for m in msgs] != ["system", "user", "assistant"]:
        return False, "messages_shape"
    if msgs[0].get("content") != SYS_W:
        return False, "system_prompt_mismatch"
    if "## 提交格式" not in str(msgs[1].get("content") or ""):
        return False, "user_prompt_shape"
    try:
        ans = json.loads(str(msgs[2].get("content") or ""))
    except Exception:  # noqa: BLE001
        return False, "answer_not_json"
    if ans.get("behavior") != "generate" or not isinstance(ans.get("actions"), list):
        return False, "answer_fields"
    nl = ans.get("netlist")
    if not isinstance(nl, dict) or not nl:
        return False, "answer_netlist_empty"
    for pins in nl.values():
        if not isinstance(pins, list) or not pins or any("." not in str(p) for p in pins):
            return False, "answer_netlist_pins"
    meta = rec.get("meta") or {}
    tok = meta.get("tokens")
    if isinstance(tok, int) and tok > int(max_len):
        return False, "tokens_over_budget"
    if not str(rec.get("id") or "").strip():
        return False, "missing_id"
    return True, "ok"


def build_mix(base_train: list[dict], draw_candidates: list[dict], wfmt_candidates: list[dict],
              rng: random.Random, forbid_uuids: set[str] | None = None,
              max_len: int = MAX_LEN) -> tuple[list[dict], dict]:
    """底料全量 + 合格 DRAW + 合格 WFMT。纯函数，不碰文件、不加载模型。"""
    forbid_uuids = forbid_uuids or set()
    base_rows = list(base_train)
    base_draw = [r for r in base_rows if categorize_row(r) == "DRAW"]

    valid_draw, rejected_draw, seen = [], [], set()
    for rec in base_draw + list(draw_candidates):
        ok, why = validate_draw_record(rec, max_len=max_len)
        if not ok:
            rejected_draw.append({"id": (rec or {}).get("id") if isinstance(rec, dict) else None, "why": why})
            continue
        rid = rec.get("id")
        if rid in seen:
            rejected_draw.append({"id": rid, "why": "dup_id"})
            continue
        if rec.get("board_uuid") and rec["board_uuid"] in forbid_uuids:
            rejected_draw.append({"id": rid, "why": "forbidden_uuid"})
            continue
        seen.add(rid)
        valid_draw.append(rec)

    valid_wfmt, rejected_wfmt = [], []
    for rec in list(wfmt_candidates):
        ok, why = validate_wfmt_row(rec, max_len=max_len)
        if not ok:
            rejected_wfmt.append({"id": (rec or {}).get("id") if isinstance(rec, dict) else None, "why": why})
            continue
        rid = rec.get("id")
        if rid in seen:
            rejected_wfmt.append({"id": rid, "why": "dup_id"})
            continue
        if rec.get("board_uuid") and rec["board_uuid"] in forbid_uuids:
            rejected_wfmt.append({"id": rid, "why": "forbidden_uuid"})
            continue
        seen.add(rid)
        valid_wfmt.append(rec)

    non_draw_base = [r for r in base_rows if categorize_row(r) != "DRAW"]
    rows = non_draw_base + valid_draw + valid_wfmt
    rng.shuffle(rows)

    # 硬断言：类别与提示词标记不串味
    for r in rows:
        cat = categorize_row(r)
        sys0 = str(r["messages"][0].get("content") or "")
        if cat == "DRAW":
            assert sys0.startswith("[TASK:DRAW]"), r.get("id")
            for m in r["messages"][1:]:
                c = str(m.get("content") or "")
                for mk in TASK_MARKERS:
                    assert mk not in c, f"DRAW 尾部出现任务标记 {mk}: {r.get('id')}"
        elif cat == "WFMT":
            assert sys0 == SYS_W, r.get("id")
            assert "[TASK:DRAW]" not in json.dumps(r["messages"], ensure_ascii=False), r.get("id")
        else:
            assert "[TASK:DRAW]" not in sys0, f"DRAW 标记泄漏进 {cat}: {r.get('id')}"

    by_cat = Counter(categorize_row(r) for r in rows)
    stats = {
        "base_rows": len(base_rows),
        "draw_valid": len(valid_draw), "draw_rejected": len(rejected_draw),
        "draw_rejected_reasons": dict(Counter(x["why"] for x in rejected_draw).most_common()),
        "draw_rejected_sample": rejected_draw[:20],
        "wfmt_valid": len(valid_wfmt), "wfmt_rejected": len(rejected_wfmt),
        "wfmt_rejected_reasons": dict(Counter(x["why"] for x in rejected_wfmt).most_common()),
        "wfmt_rejected_sample": rejected_wfmt[:20],
        "result_counts": dict(by_cat),
        "result_ratios": {k: round(v / len(rows), 4) for k, v in by_cat.items()} if rows else {},
        "draw_kinds": dict(Counter(str((r.get("meta") or {}).get("kind")) for r in valid_draw)),
        "draw_templates": dict(Counter(str((r.get("meta") or {}).get("template")) for r in valid_draw)),
        "wfmt_templates": dict(Counter(str((r.get("meta") or {}).get("template")) for r in valid_wfmt)),
    }
    return rows, stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-dir", default=str(BASE_DIR))
    ap.add_argument("--draw-files", default=DRAW_FILES)
    ap.add_argument("--wfmt-files", default=WFMT_FILES)
    ap.add_argument("--out", default=str(OUT_DIR))
    ap.add_argument("--plan-only", action="store_true", help="只落预演计划，不写混合包、不载 processor")
    ap.add_argument("--plan-out", default=str(ROOT / "reports/prep_4b_mix_v5_plan.json"))
    ap.add_argument("--done-out", default=str(ROOT / "reports/prep_4b_mix_v5_done.json"))
    args = ap.parse_args(argv)

    base_train = read_jsonl(Path(args.base_dir) / "train.jsonl")
    base_val = read_jsonl(Path(args.base_dir) / "val.jsonl")
    if not base_train:
        print(f"[mix_v5] 底料为空：{args.base_dir}/train.jsonl", flush=True)
        return 2

    draw_train, draw_val = [], []
    for f in [x.strip() for x in args.draw_files.split(",") if x.strip()]:
        for rec in read_jsonl(ROOT / f if not Path(f).is_absolute() else Path(f)):
            (draw_val if rec.get("split") == "val" else draw_train).append(rec)
    wfmt_train = []
    for f in [x.strip() for x in args.wfmt_files.split(",") if x.strip()]:
        wfmt_train += read_jsonl(ROOT / f if not Path(f).is_absolute() else Path(f))

    forbid = collect_forbid_uuids()
    rng = random.Random(RNG_SEED)
    rows, stats = build_mix(base_train, draw_train, wfmt_train, rng, forbid_uuids=forbid)
    print(f"[mix_v5] base={len(base_train)} draw={stats['draw_valid']} wfmt={stats['wfmt_valid']} "
          f"-> train mix={len(rows)} ratios={stats['result_ratios']} "
          f"rej_draw={stats['draw_rejected_reasons']} rej_wfmt={stats['wfmt_rejected_reasons']}", flush=True)

    plan = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "mode": "plan-only" if args.plan_only else "build",
        "policy": "keep_base_full+v3draw+WFMT(contract-aligned); no DRAW>=45% gate when draw is scarce",
        "base_dir": str(args.base_dir), "draw_files": args.draw_files, "wfmt_files": args.wfmt_files,
        "forbid_uuids": len(forbid), "stats": stats,
    }
    plan_p = Path(args.plan_out)
    plan_p.parent.mkdir(parents=True, exist_ok=True)
    plan_p.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[mix_v5] plan -> {plan_p}", flush=True)
    if args.plan_only:
        return 0
    if stats["draw_valid"] <= 0 and stats["wfmt_valid"] <= 0:
        print("[mix_v5] 没有任何 DRAW/WFMT 新样本，未出包", flush=True)
        return 3

    val_rows = base_val + [r for r in draw_val if validate_draw_record(r)[0]]
    rng.shuffle(val_rows)

    from transformers import AutoProcessor
    from train_qwen3vl4b_qlora import encode_sample

    print("[mix_v5] loading processor for CPU encode_sample precheck ...", flush=True)
    proc = AutoProcessor.from_pretrained(BASE_MODEL, trust_remote_code=True)

    def precheck(rs, label):
        kept, skipped, lens = [], 0, []
        for i, r in enumerate(rs):
            res = encode_sample(proc, r["messages"], MAX_LEN)
            if res is None:
                skipped += 1
                if categorize_row(r) in ("DRAW", "WFMT"):
                    raise AssertionError(f"[mix_v5] {categorize_row(r)} 样本超预算/编码失败：{r.get('id')}")
                continue
            lens.append(int(res[0].shape[1]))
            kept.append(r)
            if (i + 1) % 500 == 0:
                print(f"[mix_v5] {label} precheck {i+1}/{len(rs)} skipped={skipped}", flush=True)
        return kept, skipped, lens

    train_ok, skip_tr, lens_tr = precheck(rows, "train")
    val_ok, skip_va, lens_va = precheck(val_rows, "val")

    tok_by_cat: Counter = Counter()
    for r, n in zip(train_ok, lens_tr):
        tok_by_cat[categorize_row(r)] += int(n)
    tot_tok = sum(tok_by_cat.values()) or 1
    final_counts = dict(Counter(categorize_row(r) for r in train_ok))
    meta = {
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "policy": "keep_base_full+v3draw+WFMT",
        "trainCount": len(train_ok), "valCount": len(val_ok),
        "skippedTrain": skip_tr, "skippedVal": skip_va,
        "tokenLenMaxTrain": max(lens_tr) if lens_tr else None,
        "tokenLenP90Train": sorted(lens_tr)[int(len(lens_tr) * 0.9)] if lens_tr else None,
        "trainDist": final_counts,
        "trainRatios": {k: round(v / max(1, len(train_ok)), 4) for k, v in final_counts.items()},
        "tokenByCat": dict(tok_by_cat),
        "tokenShareByCat": {k: round(v / tot_tok, 4) for k, v in tok_by_cat.items()},
        "totalTokens": tot_tok,
        "valDist": dict(Counter(categorize_row(r) for r in val_ok)),
        "stats": stats,
        "forbidHoldoutUuidsCount": len(forbid),
    }
    # 不缩底料硬断言：DRAW/WFMT 一条不丢；底料只允许因 encode_sample 超长被预检剔除（计入 skippedTrain）
    assert final_counts.get("DRAW", 0) == stats["draw_valid"], final_counts
    assert final_counts.get("WFMT", 0) == stats["wfmt_valid"], final_counts
    base_kept = len(train_ok) - final_counts.get("DRAW", 0) - final_counts.get("WFMT", 0)
    assert base_kept == len(base_train) - skip_tr, (base_kept, len(base_train), skip_tr)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "train.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in train_ok) + "\n", encoding="utf-8")
    (out_dir / "val.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in val_ok) + "\n", encoding="utf-8")
    (out_dir / "mix_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    done_p = Path(args.done_out)
    done_p.parent.mkdir(parents=True, exist_ok=True)
    done_p.write_text(json.dumps({"ok": True, **meta}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: meta[k] for k in ("trainCount", "valCount", "skippedTrain", "trainDist",
                                           "trainRatios", "tokenShareByCat", "totalTokens")}, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
