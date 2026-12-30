import io
p=r"D:\MOD\LCEDA-PILOT\pcb\render.py"
t=io.open(p,encoding="utf-8").read()
t=t.replace("        box = [px(bx0 - m, by1 + m), px(bx1 + m, by0 - m)]",
            "        box = [px(bx0 - m, by0 - m), px(bx1 + m, by1 + m)]")
io.open(p,"w",encoding="utf-8").write(t)
print("ok")
