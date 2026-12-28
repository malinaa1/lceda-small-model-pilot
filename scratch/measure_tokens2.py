import json, sys
from pathlib import Path
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from transformers import AutoTokenizer
from actions.prompt import system_prompt

tok = AutoTokenizer.from_pretrained(r"D:\MOD\text\artifacts\base_model_v3", trust_remote_code=True)
rows = [json.loads(l) for l in open(r"D:\MOD\LCEDA-PILOT\data\toolcall_sft.jsonl", encoding="utf-8") if l.strip()]

for tag, sysmsg in (("full", system_prompt()), ("compact", system_prompt(compact=True))):
    lens = []
    for r in rows:
        prompt = tok.apply_chat_template(
            [{"role": "system", "content": sysmsg}, {"role": "user", "content": r["instruction"]}],
            tokenize=False, add_generation_prompt=True)
        ans = json.dumps(r["tools"], ensure_ascii=False)
        lens.append((len(tok(prompt)["input_ids"]) + len(tok(ans)["input_ids"]), r["id"]))
    lens.sort(reverse=True)
    print(f"{tag}: system={len(tok(sysmsg)['input_ids'])} tokens, max_total={lens[0][0]} ({lens[0][1]}), avg={sum(x[0] for x in lens)//len(lens)}")
