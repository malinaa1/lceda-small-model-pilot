import sys, json
sys.path.insert(0,".")
from actions import executor
S="166b9ec3-39e6-4063-a163-b7c27b30066a"
for d,p in [("J1","A4B9"),("J1","B1A12"),("J1","A1B12"),("S1","1"),("S1","2"),("U2","4"),("U2","1")]:
    r=executor._pin_xy(S,d,p)
    print(d,p,"->", json.dumps(r.get("value"),ensure_ascii=False) if r.get("ok") else r.get("error"))
