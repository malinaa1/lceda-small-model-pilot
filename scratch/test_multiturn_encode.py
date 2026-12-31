import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from transformers import AutoTokenizer
from train_lceda_agent import encode_multiturn

tok = AutoTokenizer.from_pretrained(r"D:\MOD\text\artifacts\base_model_v4")
j = lambda o: json.dumps(o, ensure_ascii=False, separators=(",", ":"))
msgs = [
    {"role": "system", "content": "[TASK:AGENT] sys"},
    {"role": "user", "content": "搭个电路"},
    {"role": "assistant", "content": j({"actions": [{"tool": "get_component_spec", "args": {"lcsc": "C5205141"}}]})},
    {"role": "tool", "content": '[{"tool":"get_component_spec","ok":true}]'},
    {"role": "assistant", "content": j({"actions": [{"tool": "place_symbol", "args": {"lcsc": "C5205141", "designator": "U1", "x": 600, "y": 500}}]})},
    {"role": "tool", "content": '[{"tool":"place_symbol","ok":true}]'},
    {"role": "assistant", "content": 'FINAL: {"netlist_ok":true}'},
]
enc = encode_multiturn(tok, msgs, 1280)
assert enc is not None
n = len(enc["input_ids"])
sel = [t for t, l in zip(enc["input_ids"], enc["labels"]) if l != -100]
print("total tokens", n, "assistant tokens", len(sel))
print("loss tokens decode:", repr(tok.decode(sel)))
# 超长测试
msgs2 = msgs + [{"role": "assistant", "content": "长" * 3000}]
enc2 = encode_multiturn(tok, msgs2, 1280)
print("overlong dropped ->", enc2 is None)
