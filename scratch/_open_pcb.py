import json,sys
sys.path.insert(0,".")
from actions import executor
sid="1948124a-1ebc-432a-8210-5fd6c73256fe"
code=open("actions/scripts/open_pcb.js",encoding="utf-8").read()
print(json.dumps(executor.invoke(sid,code,{"document_uuid":"5c9357c5123304c0"},90000),ensure_ascii=False)[:400])
