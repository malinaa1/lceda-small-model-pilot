import json, hashlib
from pathlib import Path
ROOT=Path(r"D:\MOD\LCEDA-PILOT")
SYS="[TASK:AGENT] 你是嘉立创EDA专业版设计助手。只输出 JSON 动作（工具名+参数），每步动作由服务端执行并回读校验；不编造不存在的工具或参数。"
rows=[json.loads(l) for l in open(ROOT/"data/toolcall_sft.jsonl",encoding="utf-8") if l.strip()]
out=[]; n=0
for r in rows:
    tools=r.get("tools") or []
    q=r.get("instruction","")
    pre=r.get("pre")
    if pre: q=q+"\n[当前状态] "+json.dumps(pre,ensure_ascii=False)
    if not tools: continue
    # 单个/多个动作统一成动作序列
    if isinstance(tools,list) and tools and isinstance(tools[0],dict) and "action" in tools[0]:
        ans=json.dumps({"actions":[{"tool":t.get("action"),"args":t.get("arguments",{})} for t in tools]},ensure_ascii=False)
    else:
        ans=json.dumps({"actions":tools},ensure_ascii=False)
    h=int(hashlib.sha1(("agent|"+r.get("id","")).encode()).hexdigest()[:8],16)%10
    out.append({"task_type":"AGENT","id":"traj#"+r.get("id",""),
        "board_uuid":None,"split":"val" if h==0 else "train","images":[],
        "messages":[{"role":"system","content":SYS},{"role":"user","content":q},{"role":"assistant","content":ans}],
        "loss_mask":"assistant_only","meta":{"sub":"tool_plan","kind":r.get("kind"),"steps":len(tools),"verified":False}})
    n+=1
p=ROOT/"data/sft_v5/traj_smoke.jsonl"
with open(p,"w",encoding="utf-8") as f:
    for x in out: f.write(json.dumps(x,ensure_ascii=False)+"\n")
print(json.dumps({"n":n,"train":sum(1 for x in out if x["split"]=="train"),"val":sum(1 for x in out if x["split"]=="val")},ensure_ascii=False))
