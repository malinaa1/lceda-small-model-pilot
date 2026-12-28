import json, sys
from pathlib import Path
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from transformers import AutoTokenizer
from actions.prompt import system_prompt

tok = AutoTokenizer.from_pretrained(r"D:\MOD\text\artifacts\base_model_v3", trust_remote_code=True)
sysmsg = system_prompt()
rows = [json.loads(l) for l in open(r"D:\MOD\LCEDA-PILOT\data\toolcall_sft.jsonl", encoding="utf-8") if l.strip()]
lens = []
for r in rows:
    prompt = tok.apply_chat_template(
        [{"role": "system", "content": sysmsg}, {"role": "user", "content": r["instruction"]}],
        tokenize=False, add_generation_prompt=True)
    ans = json.dumps(r["tools"], ensure_ascii=False)
    n_p = len(tok(prompt)["input_ids"])
    n_a = len(tok(ans)["input_ids"])
    lens.append((n_p, n_a, n_p + n_a, r["id"]))
lens.sort(key=lambda x: -x[2])
print("system prompt tokens:", len(tok(sysmsg)["input_ids"]))
print("max total:", lens[0][2], lens[0][3])
print("top5:", [(x[2], x[3]) for x in lens[:5]])
print("avg total:", sum(x[2] for x in lens) // len(lens))
