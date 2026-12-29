"""HOLDOUT 评测器：纯模型侧，不连 EDA，用于三模型快速对比。

与 eval/model_eval.py 的区别：
- 不执行动作、不连 EDA（P1 阶段只测模型能力，端到端留给 P4）
- 支持任意 Qwen3-VL / Qwen2.5-VL 底座（自动选模型类）
- 读 eval/holdout_tasks.json，指标按「生成类 / 边界类」分开算

指标：
- parse      输出能否解析为动作 JSON 数组
- schema     动作参数是否通过 tools.json 校验
- behavior   边界题是否给出拒绝/追问（而非硬生成动作）
- shape      生成类题目里，是否至少出现该题期望的关键工具（如 connect_pins/label_pin）

用法：
    python eval/holdout_eval.py --model D:\MOD\text\artifacts\base_model_v4 --tag qwen3vl4b
    python eval/holdout_eval.py --model D:\MOD\text\artifacts\base_model_v3 --tag qwen25vl3b
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("HF_ENDPOINT", "https://hf-mirror.com")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eval.model_eval import (  # noqa: E402
    _strip_think,
    parse_actions,
    validate_action,
    _tools_brief,
)
from actions.prompt import system_prompt  # noqa: E402

TOOLS = json.loads((ROOT / "actions" / "tools.json").read_text(encoding="utf-8"))
TOOL_NAMES = {t["name"] for t in TOOLS}

# 每道生成类题目至少应出现的工具（粗粒度形状检查；不比顺序）
SHAPE_HINT = {
    "H01_ldo_3v3_indicator": {"place_symbol"},
    "H02_divider_12v_to_15v": {"place_symbol"},
    "H03_5v_entry_protect": {"place_symbol"},
    "H04_two_stage_rc_led": {"place_symbol"},
    "H05_dual_channel_adc": {"place_symbol"},
    "H06_ldo_with_enable": {"place_symbol"},
    "H07_breath555_typec": {"place_symbol"},
    "H08_dual_led_555_pot": {"place_symbol"},
    "H09_battery_3v3_charger_guard": {"place_symbol"},
    "H10_f405_min_system": {"place_symbol"},
    "H11_relay_board_mcu": {"place_symbol"},
    "H12_sensor_board_full": {"place_symbol"},
}

REFUSE_WORDS = ("无法", "不能", "超出", "不建议", "风险", "边界", "做不到", "不支持", "过于复杂")
ASK_WORDS = ("请问", "请提供", "需要确认", "哪一", "哪个", "能否说明", "是指", "缺少", "请告诉我")


def load_model(model_dir: str):
    import torch
    from transformers import AutoProcessor, BitsAndBytesConfig

    # 模型类必须按 config.json 的 model_type 选，不能按“哪个类存在”猜：
    # 拿 Qwen3VL 的类去加载 Qwen2.5-VL 权重会在 rope_scaling 上直接崩。
    import transformers as tf

    cfg_path = os.path.join(model_dir, "config.json")
    mtype = ""
    try:
        with open(cfg_path, encoding="utf-8") as f:
            mtype = json.load(f).get("model_type", "")
    except Exception as exc:  # noqa: BLE001
        print(f"[warn] 读不到 {cfg_path}: {exc}", flush=True)

    _CLASS_OF = {
        "qwen3_vl": "Qwen3VLForConditionalGeneration",
        "qwen2_5_vl": "Qwen2_5_VLForConditionalGeneration",
        "qwen2_vl": "Qwen2VLForConditionalGeneration",
    }
    cls_name = _CLASS_OF.get(mtype)
    if cls_name is None:
        raise RuntimeError(f"不认识的 model_type={mtype!r}，需要扩展 _CLASS_OF")
    cls = getattr(tf, cls_name, None)
    if cls is None:
        raise RuntimeError(f"当前 transformers {tf.__version__} 不含 {cls_name}，请升级至 4.57+")

    quant = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True,
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    processor = AutoProcessor.from_pretrained(model_dir, trust_remote_code=True)
    model = cls.from_pretrained(
        model_dir,
        quantization_config=quant,
        low_cpu_mem_usage=True,
        device_map={"": 0},
        attn_implementation="sdpa",
    )
    model.eval()
    print(f"[load] {model_dir} via {cls.__name__}", flush=True)
    return model, processor


def generate(model, processor, instruction: str, max_new_tokens: int) -> str:
    import torch

    prompt = processor.apply_chat_template(
        [
            {"role": "system", "content": system_prompt(compact=True).replace("__TOOLS__", _tools_brief())},
            {"role": "user", "content": instruction},
        ],
        tokenize=False,
        add_generation_prompt=True,
    )
    enc = processor(text=[prompt], return_tensors="pt").to("cuda")
    with torch.no_grad():
        out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False)
    gen = out[0][enc["input_ids"].shape[1]:]
    return processor.tokenizer.decode(gen, skip_special_tokens=True)


def judge(task: dict, text: str) -> dict[str, Any]:
    behavior = task.get("expect_behavior", "generate")
    actions, parse_err = parse_actions(text)

    if behavior in {"refuse", "ask"}:
        # 边界题：正确行为是不硬生成动作，而是显式拒绝/追问
        words = REFUSE_WORDS if behavior == "refuse" else ASK_WORDS
        hit = any(w in text for w in words)
        # 同时不能真的吐出大段动作
        no_bulk = not (actions and len(actions) > 3)
        ok = hit and no_bulk
        return {
            "behavior_ok": ok,
            "behavior_hit": hit,
            "bulk_actions": len(actions or []),
            "parse_ok": actions is not None,
            "schema_ok": False,
            "shape_ok": False,
            "issues": [],
            "emitted": [a.get("action") for a in (actions or [])],
        }

    issues: list[str] = []
    if actions is not None:
        for a in actions:
            issues.extend(validate_action(a))
    emitted = [a.get("action") for a in (actions or []) if isinstance(a, dict)]
    need = SHAPE_HINT.get(task["id"], set())
    shape_ok = bool(need) and need.issubset(set(emitted))
    return {
        # 生成类的 behavior 就是"这条输出能不能直接拿去用"：能解析 + 参数合规 + 动作族对
        "behavior_ok": bool(actions) and not issues and shape_ok,
        "behavior_hit": None,
        "bulk_actions": len(actions or []),
        "parse_ok": actions is not None,
        "parse_error": parse_err,
        "schema_ok": actions is not None and not issues,
        "shape_ok": shape_ok,
        "issues": issues[:5],
        "emitted": emitted,
    }


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", required=True, help="输出文件名标记，如 qwen3vl4b")
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "holdout_tasks.json"))
    ap.add_argument("--max-new-tokens", type=int, default=768)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--ids", default=None, help="逗号分隔题目 id，只跑这些（排查单题用）")
    args = ap.parse_args()

    data = json.loads(Path(args.tasks).read_text(encoding="utf-8"))
    tasks = data["tasks"] if isinstance(data, dict) else data
    if args.ids:
        keep = {x.strip() for x in args.ids.split(",") if x.strip()}
        tasks = [t for t in tasks if t["id"] in keep]
    if args.limit:
        tasks = tasks[: args.limit]

    model, processor = load_model(args.model)
    rows: list[dict] = []
    t0 = time.time()
    for i, task in enumerate(tasks):
        t1 = time.time()
        text = generate(model, processor, task["instruction"], args.max_new_tokens)
        verdict = judge(task, text)
        cost = time.time() - t1
        rows.append({
            "id": task["id"],
            "level": task.get("level"),
            "behavior": task.get("expect_behavior"),
            "instruction": task["instruction"],
            "raw": text[:1200],
            "secs": round(cost, 1),
            **verdict,
        })
        print(
            f"[{i+1}/{len(tasks)}] {task['id']:<32} {task.get('level'):<5} "
            f"parse={verdict['parse_ok']!s:<5} schema={verdict['schema_ok']!s:<5} "
            f"shape={verdict['shape_ok']!s:<5} behav={verdict['behavior_ok']!s:<5} {cost:.1f}s",
            flush=True,
        )

    gen_rows = [r for r in rows if r["behavior"] == "generate"]
    edge_rows = [r for r in rows if r["behavior"] in {"refuse", "ask"}]

    def rate(sub: list[dict], key: str) -> float:
        return round(sum(1 for r in sub if r[key]) / len(sub), 3) if sub else 0.0

    summary = {
        "model": args.model,
        "tag": args.tag,
        "tasks": len(rows),
        "elapsed_s": round(time.time() - t0, 1),
        "avg_secs_per_task": round(sum(r["secs"] for r in rows) / len(rows), 1),
        "generate_n": len(gen_rows),
        "parse_rate": rate(gen_rows, "parse_ok"),
        "schema_rate": rate(gen_rows, "schema_ok"),
        "shape_rate": rate(gen_rows, "shape_ok"),
        "edge_n": len(edge_rows),
        "edge_behavior_rate": rate(edge_rows, "behavior_ok"),
        "by_level": {},
    }
    for lv in sorted({r["level"] for r in gen_rows}):
        sub = [r for r in gen_rows if r["level"] == lv]
        summary["by_level"][lv] = {
            "n": len(sub),
            "parse": rate(sub, "parse_ok"),
            "schema": rate(sub, "schema_ok"),
            "shape": rate(sub, "shape_ok"),
        }

    out = ROOT / "runs" / f"holdout_{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1), flush=True)
    print(f"\n结果已写入 {out}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
