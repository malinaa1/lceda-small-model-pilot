"""用训练好的 Adapter 对一句话做工具调用推理。"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import torch

ROOT = Path(__file__).resolve().parent
OLD_SRC = Path(r"D:\MOD\text\src")
sys.path.insert(0, str(OLD_SRC))
from modeling_v3 import load_model_and_processor  # noqa: E402

BASE_MODEL = Path(r"D:\MOD\text\artifacts\base_model_v3")
ADAPTER_DIR = ROOT / "artifacts" / "lceda_adapter"
SYSTEM = "你是嘉立创EDA专业版助手。根据用户指令，只输出JSON数组形式的高层动作调用，每个元素包含 action 和 arguments。"


def main() -> None:
    instruction = sys.argv[1] if len(sys.argv) > 1 else "生成一个 DCDC 5V 电路"
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model, processor = load_model_and_processor(BASE_MODEL, adapter_dir=ADAPTER_DIR)
    prompt = processor.apply_chat_template(
        [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": instruction},
        ],
        tokenize=False,
        add_generation_prompt=True,
    )
    enc = processor.tokenizer(prompt, return_tensors="pt").to(device)
    with torch.no_grad():
        # 与 eval/holdout_eval_v4.py 保持同一套防复读参数：贪心解码在短指令上会原地打转。
        out = model.generate(**enc, max_new_tokens=512, do_sample=False,
                             no_repeat_ngram_size=8, repetition_penalty=1.15)
    text = processor.tokenizer.decode(out[0][enc["input_ids"].shape[1] :], skip_special_tokens=True)
    text = text.strip()
    m = re.search(r"\[.*\]", text, re.S)
    if not m:
        print(json.dumps({"raw": text, "tools": [], "parse_error": "no_json_array"}, ensure_ascii=False, indent=2))
        return
    try:
        tools = json.loads(m.group(0))
    except Exception as e:
        print(json.dumps({"raw": text, "tools": [], "parse_error": str(e)}, ensure_ascii=False, indent=2))
        return
    print(json.dumps({"raw": text, "tools": tools}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
