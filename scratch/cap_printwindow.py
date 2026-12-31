import ctypes
import ctypes.wintypes as wt
import subprocess
import time
import sys
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT")
from actions import executor
from PIL import Image

SID = "e5d77ea3-5b96-47a3-99b1-09d025a2ea26"
# 缩放到全板（全对象视图）并取消元件选中高亮，便于看铜皮
executor.invoke(SID, r"""
try { await eda.dmt_EditorControl.activateDocument('5be1cfaad4a014bb'); } catch(e) {}
try { if (eda.pcb_SelectControl && eda.pcb_SelectControl.clearSelected) eda.pcb_SelectControl.clearSelected(); } catch(e) {}
try { if (eda.pcb_EditorCanvas.zoomToAll) eda.pcb_EditorCanvas.zoomToAll(); } catch(e) {}
try { if (eda.pcb_EditorCanvas.zoomToBoardOutline) eda.pcb_EditorCanvas.zoomToBoardOutline(); } catch(e) {}
await new Promise(r=>setTimeout(r,1500));
return 1;
""", timeout_ms=30000)

pids_out = subprocess.check_output([
    "powershell", "-NoProfile", "-Command",
    "(Get-Process | Where-Object { $_.Path -like '*lceda*' -or $_.Name -like '*lceda*' }).Id"
], text=True)
pid_set = {int(x.strip()) for x in pids_out.split() if x.strip().isdigit()}

user32 = ctypes.windll.user32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    user32.SetProcessDPIAware()

found = []
EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)

def cb(hwnd, lparam):
    if user32.IsWindowVisible(hwnd):
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pid_set:
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            if "专业版" in buf.value:
                found.append(hwnd)
    return True

user32.EnumWindows(EnumWindowsProc(cb), 0)
hwnd = found[0]

# 最大化 EDA 窗口（让后续夜间截图也完整），但不强制置顶
user32.ShowWindow(hwnd, 3)
time.sleep(1.5)

rect = wt.RECT()
user32.GetWindowRect(hwnd, ctypes.byref(rect))
w, h = rect.right - rect.left, rect.bottom - rect.top

# PrintWindow 抓窗口自身内容
hwndDC = user32.GetWindowDC(hwnd)
mfcDC = ctypes.windll.gdi32.CreateCompatibleDC(hwndDC)
bitmap = ctypes.windll.gdi32.CreateCompatibleBitmap(hwndDC, w, h)
ctypes.windll.gdi32.SelectObject(mfcDC, bitmap)
# PW_RENDERFULLCONTENT = 2
user32.PrintWindow(hwnd, mfcDC, 2)

import ctypes as c
class BITMAPINFOHEADER(c.Structure):
    _fields_ = [("biSize", c.c_uint32), ("biWidth", c.c_int32), ("biHeight", c.c_int32),
                ("biPlanes", c.c_uint16), ("biBitCount", c.c_uint16), ("biCompression", c.c_uint32),
                ("biSizeImage", c.c_uint32), ("biXPelsPerMeter", c.c_int32), ("biYPelsPerMeter", c.c_int32),
                ("biClrUsed", c.c_uint32), ("biClrImportant", c.c_uint32)]
bmi = BITMAPINFOHEADER()
bmi.biSize = c.sizeof(BITMAPINFOHEADER)
bmi.biWidth = w
bmi.biHeight = -h
bmi.biPlanes = 1
bmi.biBitCount = 32
bmi.biCompression = 0
buf = c.create_string_buffer(w * h * 4)
ctypes.windll.gdi32.GetDIBits(mfcDC, bitmap, 0, h, buf, c.byref(bmi), 0)
img = Image.frombuffer("RGBA", (w, h), buf, "raw", "BGRA", 0, 1).convert("RGB")
out = r"D:\MOD\LCEDA-PILOT\reports\screenshots\stitching_verified_full_clean.png"
img.save(out)
ctypes.windll.gdi32.DeleteObject(bitmap)
ctypes.windll.gdi32.DeleteDC(mfcDC)
user32.ReleaseDC(hwnd, hwndDC)
print("saved", out, img.size)
