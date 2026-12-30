import io
p=r"D:\MOD\LCEDA-PILOT\pcb\route.py"
t=io.open(p,encoding="utf-8").read()
t=t.replace('"GND": 0,','"GND": 4,')
io.open(p,"w",encoding="utf-8").write(t)
print("GND tier ->", '"GND": 4,' in t)
