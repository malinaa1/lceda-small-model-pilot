"""把 GND 的布线次序提到最前（TIER 0）：地网先占底层通道，信号再绕。"""
import io, re

p = r"D:\MOD\LCEDA-PILOT\pcb\route.py"
t = io.open(p, encoding="utf-8").read()

i0 = t.index("TIER = {")
i1 = t.index("}", i0)
block = t[i0:i1]
print("原 TIER 块：\n" + block)

new = re.sub(r"\"GND\"\s*:\s*\d", '"GND": 0', block)
if new == block:
    new = block.replace("TIER = {", 'TIER = {\n        "GND": 0,', 1)
t = t[:i0] + new + t[i1:]
io.open(p, "w", encoding="utf-8").write(t)
print("新块：\n" + new)
