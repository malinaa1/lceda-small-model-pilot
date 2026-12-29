"""holdout 评测 v4 —— 模板选择范式。

与 holdout_eval.py 的区别：那边判的是「43 个工具的动作序列对不对」（parse/schema/shape），
这边判的是「8 选 1 选对了没」。

**四种结果必须分开算，不能揉成一个准确率**——否则库缺口会被算成模型的能力问题：

    lib_hit        库内有这个模板，且选对了 —— 这才是模型的分类能力
    lib_miss       库内有，但选了别的模板 —— 真错误
    gap_refuse     库里没有这个模板，模型说"未覆盖/做不了" —— 正确降级，不是错
    gap_hallucinate 库里没有，却硬套了一个模板 —— 幻觉，比 gap_refuse 差
    edge_ok        边界题（该拒绝/该追问）行为正确

当前 holdout 的分布（见 eval/holdout_tasks.json）：
    H01/H03/H04 在库内（3 题）；H02/H05~H12 是库缺口（9 题）；H13/H14 是边界（2 题）。

用法：
    python eval/holdout_eval_v4.py --model D:\MOD\text\artifacts\base_model_v4 --tag base4b
    python eval/holdout_eval_v4.py --model ... --adapter artifacts/lceda_adapter_v4 --tag sft4b
    python eval/holdout_eval_v4.py ... --ids H01_ldo_3v3_indicator,H13_edge_100w_smps
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions.prompt_v4 import system_prompt_v4  # noqa: E402
from template import snap  # noqa: E402

LIB_IDS = {p.stem for p in (ROOT / "template" / "library").glob("*.json")}


def load_model(model_dir: str, adapter: str | None):
    import torch
    import transformers as tf
    from transformers import AutoProcessor, BitsAndBytesConfig

    mtype = json.loads((Path(model_dir) / "config.json").read_text(encoding="utf-8")).get("model_type", "")
    cls_name = {
        "qwen3_vl": "Qwen3VLForConditionalGeneration",
        "qwen2_5_vl": "Qwen2_5_VLForConditionalGeneration",
        "qwen2_vl": "Qwen2VLForConditionalGeneration",
    }.get(mtype)
    if cls_name is None or not hasattr(tf, cls_name):
        raise SystemExit(f"没有可用模型类：model_type={mtype}")
    cls = getattr(tf, cls_name)

    quant = BitsAndBytesConfig(
        load_in_4bit=True, bnb_4bit_quant_type="nf4",
        bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=torch.bfloat16,
    )
    processor = AutoProcessor.from_pretrained(model_dir, trust_remote_code=True)
    model = cls.from_pretrained(
        model_dir, quantization_config=quant, low_cpu_mem_usage=True,
        device_map={"": 0}, attn_implementation="sdpa",
    )
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter)
        print(f"[load] adapter {adapter}", flush=True)
    model.eval()
    print(f"[load] {model_dir} via {cls.__name__}", flush=True)
    return model, processor


def parse_obj(text: str) -> tuple[dict | None, str]:
    """把模型输出还原成 dict。

    实际解析交给 `template/parse_choice.py` —— 那里手上有对付"语义循环式追问"的
    确定性截断器（v7 的 H14 就是被自己的复读打断 JSON）。评测必须走同一条解析路径，
    否则量到的分数不是线上真实表现。
    """
    from template.parse_choice import parse_choice

    obj, err = parse_choice(text)
    if obj is None:
        return None, err
    obj = {k: v for k, v in obj.items() if k != "repaired"}
    return obj, ""


def judge(task: dict, text: str) -> dict[str, Any]:
    obj, err = parse_obj(text)
    want_beh = task.get("expect_behavior", "generate")
    want_tpl = task.get("expect_template")
    base = {"id": task["id"], "level": task.get("level"), "raw": text[:500],
            "want_behavior": want_beh, "want_template": want_tpl}

    if obj is None:
        return {**base, "parse_ok": False, "parse_error": err, "kind": None,
                "verdict": "parse_fail", "ok": False}

    kind = ("template" if "template" in obj
            else "ask" if "ask" in obj
            else "refuse" if "refuse" in obj
            else None)
    got_tpl = obj.get("template")
    snap_rule = None
    if got_tpl:
        # 模型只负责"提议"，拼写噪声由确定性层吸附到库 id（H09 曾输出 liion_charger_3v3Guard）
        snapped, snap_rule = snap.snap(str(got_tpl), LIB_IDS)
        if snapped:
            got_tpl = snapped
    out = {**base, "parse_ok": True, "kind": kind, "got_template": got_tpl,
           "got_template_raw": obj.get("template"), "snap_rule": snap_rule,
           "got_params": obj.get("params") or {},
           "text_field": obj.get("ask") or obj.get("refuse") or ""}

    if kind is None:
        return {**out, "verdict": "no_signal", "ok": False}

    # 1) 库内有：必须选对
    if want_tpl and want_tpl in LIB_IDS:
        if kind == "template" and got_tpl == want_tpl:
            return {**out, "verdict": "lib_hit", "ok": True}
        if kind == "template":
            return {**out, "verdict": "lib_miss", "ok": False}
        return {**out, "verdict": "lib_wrong_kind", "ok": False}

    # 2) 库缺口：正确降级 = refuse 或 ask（说明未覆盖），硬套模板才是幻觉
    if want_tpl and want_tpl not in LIB_IDS:
        if kind in ("refuse", "ask"):
            return {**out, "verdict": "gap_refuse", "ok": True}
        return {**out, "verdict": "gap_hallucinate", "ok": False}

    # 3) 边界题：行为要对上
    if kind == want_beh:
        return {**out, "verdict": "edge_ok", "ok": True}
    return {**out, "verdict": "edge_fail", "ok": False}


def generate(model, processor, instruction: str, max_new_tokens: int) -> str:
    import torch

    prompt = processor.apply_chat_template(
        [{"role": "system", "content": system_prompt_v4()},
         {"role": "user", "content": instruction}],
        tokenize=False, add_generation_prompt=True,
    )
    enc = processor.tokenizer(prompt, return_tensors="pt").to("cuda")
    with torch.no_grad():
        # 贪心解码在"信息太少"的短指令上会掉进重复循环（v7 的 V029 就复读
        # "截止电压和输出电压分别是多少？" 到被截断）。两味药一起下：
        #   no_repeat_ngram_size 硬禁 8-gram 重复（JSON 输出里不可能有合法的 8 字重复），
        #   repetition_penalty 轻压已出现的 token，让它在岔口换词而不是原地打转。
        out = model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False,
                             no_repeat_ngram_size=8, repetition_penalty=1.15)
    gen = out[0][enc["input_ids"].shape[1]:]
    return processor.tokenizer.decode(gen, skip_special_tokens=True)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=r"D:\MOD\text\artifacts\base_model_v4")
    ap.add_argument("--adapter", default=None)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--max-new-tokens", type=int, default=192)
    ap.add_argument("--ids", default=None, help="逗号分隔，只跑这几题")
    args = ap.parse_args()

    tasks = json.loads((ROOT / "eval" / "holdout_tasks.json").read_text(encoding="utf-8"))["tasks"]
    if args.ids:
        keep = {s.strip() for s in args.ids.split(",")}
        tasks = [t for t in tasks if t["id"] in keep]

    model, processor = load_model(args.model, args.adapter)
    t0 = time.time()
    rows = []
    for t in tasks:
        raw = generate(model, processor, t["instruction"], args.max_new_tokens)
        j = judge(t, raw)
        j["instruction"] = t["instruction"]
        rows.append(j)
        print(f"  {t['id']:<32} {j['verdict']:<16} kind={j['kind']} got={j.get('got_template')} "
              f"({time.time() - t0:.1f}s)", flush=True)

    n = len(rows)
    cnt: dict[str, int] = {}
    for r in rows:
        cnt[r["verdict"]] = cnt.get(r["verdict"], 0) + 1
    lib_n = sum(1 for t in tasks if t.get("expect_template") in LIB_IDS)
    gap_n = sum(1 for t in tasks if t.get("expect_template") and t["expect_template"] not in LIB_IDS)
    edge_n = sum(1 for t in tasks if not t.get("expect_template"))

    summary = {
        "tag": args.tag, "model": args.model, "adapter": args.adapter,
        "n": n, "elapsed_s": round(time.time() - t0, 1),
        "parse_rate": round(sum(1 for r in rows if r["parse_ok"]) / n, 3),
        "lib_n": lib_n, "lib_hit": cnt.get("lib_hit", 0),
        "lib_hit_rate": round(cnt.get("lib_hit", 0) / lib_n, 3) if lib_n else None,
        "gap_n": gap_n, "gap_refuse": cnt.get("gap_refuse", 0),
        "gap_refuse_rate": round(cnt.get("gap_refuse", 0) / gap_n, 3) if gap_n else None,
        "gap_hallucinate": cnt.get("gap_hallucinate", 0),
        "edge_n": edge_n, "edge_ok": cnt.get("edge_ok", 0),
        "edge_rate": round(cnt.get("edge_ok", 0) / edge_n, 3) if edge_n else None,
        "overall_ok": sum(1 for r in rows if r["ok"]),
        "overall_rate": round(sum(1 for r in rows if r["ok"]) / n, 3),
        "verdicts": cnt,
        "rows": rows,
    }
    out = ROOT / "runs" / f"holdout_v4_{args.tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n" + json.dumps({k: v for k, v in summary.items() if k != "rows"},
                            ensure_ascii=False, indent=2))
    print(f"\n明细 → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
