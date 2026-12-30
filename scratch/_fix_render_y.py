"""修 render.py 的 y 轴方向：EDA 里 y 增大是向下，之前按 (y1-y) 画等于把整板上下翻转。"""
import io

p = r"D:\MOD\LCEDA-PILOT\pcb\render.py"
t = io.open(p, encoding="utf-8").read()

old = """    def px(x: float, y: float):
        return ((x - x0 + PAD) * SCALE, (y1 - y + PAD) * SCALE)"""
new = """    def px(x: float, y: float):
        # EDA 的 PCB 坐标 y 向下增大（板框 y0 在上、y1 在下），
        # 之前写成 (y1 - y) 等于把整块板上下翻转，看图会得出相反结论。
        return ((x - x0 + PAD) * SCALE, (y - y0 + PAD) * SCALE)"""
assert old in t
t = t.replace(old, new, 1)

old_rect = "    d.rectangle([px(x0, y1), px(x1, y0)], outline=(240, 80, 200), width=3)"
new_rect = "    d.rectangle([px(x0, y0), px(x1, y1)], outline=(240, 80, 200), width=3)"
assert old_rect in t
t = t.replace(old_rect, new_rect, 1)

old_last = "    d.rectangle([px(x0, y1), px(x1, y0)], outline=(255, 90, 210), width=4)"
new_last = "    d.rectangle([px(x0, y0), px(x1, y1)], outline=(255, 90, 210), width=4)"
assert old_last in t
t = t.replace(old_last, new_last, 1)

io.open(p, "w", encoding="utf-8").write(t)
print("render.py 已修 y 轴")
