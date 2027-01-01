import json
import subprocess
import time
from pathlib import Path

EXE = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
ROOT = Path(r"D:\MOD\LCEDA-PILOT")
DESKTOP_SID = "ddadad08-66b8-4fd4-baeb-df779ab0c84a"
PROBE = str(ROOT / "scratch/probe_user.js")
OPEN = str(ROOT / "actions/scripts/open_project.js")

q = json.loads((ROOT / "data/oshwhub/overnight_failed_queue.json").read_text(encoding="utf-8"))
test_items = [x for x in q if "尚未登录" in str(x.get("err", ""))][:2]
print("test candidates from failed queue:", [(x["uuid"], x.get("name")) for x in test_items])


def run_cli(args, timeout=60):
    p = subprocess.run([EXE] + args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
    for line in (p.stdout or "").splitlines():
        line = line.strip()
        if line.startswith("{") and '"ok"' in line:
            try:
                return json.loads(line)
            except Exception:
                pass
    return {"ok": False, "raw": ((p.stdout or "") + (p.stderr or ""))[-200:]}


def invoke(sid, code_file, args=None, timeout=120):
    cmd = ["invoke", "--session", sid, "--code-file", code_file, "--timeout", str(timeout * 1000)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    return run_cli(cmd, timeout=timeout + 20)


# 1) 桌面已登录会话 userinfo
r_desk_u = invoke(DESKTOP_SID, PROBE, timeout=20)
print("[desktop] getUserInfo:", str(r_desk_u.get("value") or r_desk_u)[:300])

# 2) 新开 headless 会话
rh = run_cli(["open", "--headless", "true"], timeout=60)
sid_h = (rh.get("value") or {}).get("sessionId")
print("[headless-new] sessionId:", sid_h)
if sid_h and sid_h != DESKTOP_SID:
    time.sleep(4)
    print("[headless-new] getUserInfo:", str(invoke(sid_h, PROBE, timeout=20).get("value"))[:300])
    if test_items:
        u = test_items[0]["uuid"]
        r = invoke(sid_h, OPEN, {"project_uuid": u}, timeout=60)
        print("[headless-new] openProject err-item:", r.get("ok"), str(r.get("value") or r.get("error"))[:200])

# 3) 新可见窗口会话 (--no-headless)
rv = run_cli(["open", "--headless", "false"], timeout=60)
sid_v = (rv.get("value") or {}).get("sessionId")
print("[visible-new] sessionId:", sid_v)
try:
    if sid_v and sid_v not in (DESKTOP_SID, sid_h):
        time.sleep(6)
        print("[visible-new] getUserInfo:", str(invoke(sid_v, PROBE, timeout=20).get("value"))[:300])
        if test_items:
            u = test_items[0]["uuid"]
            r = invoke(sid_v, OPEN, {"project_uuid": u}, timeout=90)
            print("[visible-new] openProject err-item:", r.get("ok"), str(r.get("value") or r.get("error"))[:200])
finally:
    # 关闭测试会话（绝不 close 桌面会话）
    for sid in (sid_v, sid_h):
        if sid and sid != DESKTOP_SID:
            res = run_cli(["session", "close", "--session", sid, "--destroy"], timeout=30)
            print("closed test session", sid[:8], res.get("ok"))
