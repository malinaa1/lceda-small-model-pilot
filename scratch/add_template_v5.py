import json, hashlib
from pathlib import Path
ROOT=Path(r"D:\MOD\LCEDA-PILOT")
SYS="[TASK:TEMPLATE] 你是嘉立创EDA专业版设计助手。先判断需求命中的模板族并给参数；无法命中模板或信息不足时按约定输出 null/追问。"
rows=[json.loads(l) for l in open(ROOT/"data/template_sft_v4.jsonl",encoding="utf-8") if l.strip()]
out_t=open(ROOT/"data/sft_v5/train.jsonl","a",encoding="utf-8"); out_v=open(ROOT/"data/sft_v5/val.jsonl","a",encoding="utf-8")
n=0
for r in rows:
    instr=r.get("instruction") or r.get("q") or ""
    tgt=r.get("target") or r.get("a") or {}
    h=int(hashlib.sha1(("tmpl|"+instr).encode()).hexdigest()[:8],16)%10
    rec={"task_type":"TEMPLATE","id":f"tmpl#{r.get('id')}","board_uuid":None,
         "split":"val" if h==0 else "train","images":[],
         "messages":[{"role":"system","content":SYS},{"role":"user","content":instr},
                     {"role":"assistant","content":json.dumps(tgt,ensure_ascii=False)}],
         "loss_mask":"assistant_only","meta":{"sub":"template_select"}}
    (out_v if h==0 else out_t).write(json.dumps(rec,ensure_ascii=False)+"\n"); n+=1
out_t.close(); out_v.close()
print("template merged",n)
