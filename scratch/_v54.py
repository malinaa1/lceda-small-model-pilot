import json
st=json.load(open(r"runs\pcb_state_v54.json",encoding="utf-8"))
print("outline src:", st.get("outline"))
