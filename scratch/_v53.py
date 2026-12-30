import json
st=json.load(open(r"runs\pcb_state_v53.json",encoding="utf-8"))
print("outline src:", st.get("outline"))
bt=[c for c in st["components"] if c["designator"]=="BT1"][0]
print("BT1 layer:", bt.get("layer"))
