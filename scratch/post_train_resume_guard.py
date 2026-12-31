# -*- coding: utf-8 -*-
"""训后自动恢复守护（detached 独立运行）：
等待 4B QLoRA 训练进程结束 → 重启嘉立创 EDA → 打开项目/激活 PCB2 → 同步 SID → 重启通宵总控。
无论训练正常完成还是异常退出都会执行恢复，绝不把桌面留在关闭状态。
"""
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))

LOG = ROOT / "scratch/train_logs/post_train_resume.log"
OLD_SID = "e5d77ea3-5b96-47a3-99b1-09d025a2ea26"
PROJ_UUID = "86a0659a9e4d44cca9e0c584dc86041e"
PCB_UUID = "5be1cfaad4a014bb"


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def train_pids():
    out = subprocess.check_output([
        "powershell", "-NoProfile", "-Command",
        "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*train_qwen3vl4b_qlora.py*' -and $_.CommandLine -notlike '*powershell*' } | Select-Object -ExpandProperty ProcessId"
    ], text=True).strip()
    return [int(x) for x in out.split() if x.strip().isdigit()]


log("guard started, waiting for training process to finish")
t_wait = time.time()
rep_path = ROOT / "runs/4b_mix_v1_train_report.json"
while True:
    pids = train_pids()
    if not pids:
        log(f"training processes exited after {time.time()-t_wait:.0f}s; report_exists={rep_path.exists()}")
        break
    if time.time() - t_wait > 3600:
        log("guard max wait 3600s exceeded; proceeding to recovery check")
        break
    time.sleep(15)

time.sleep(8)

# 1) 启动 EDA 桌面
exe = r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe"
log(f"starting EDA GUI: {exe}")
subprocess.Popen([exe], creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP, close_fds=True)

from actions import executor  # noqa: E402

# 2) 等待会话可用并获取桌面会话 ID
new_sid = None
sessions_dump = None
for attempt in range(40):
    time.sleep(6)
    try:
        ls = executor.list_sessions()
        val = ls.get("value") or {}
        slist = val.get("sessions") if isinstance(val, dict) else None
        if slist is None and isinstance(val, list):
            slist = val
        if isinstance(slist, list) and slist:
            sessions_dump = slist
            ids = []
            for s in slist:
                if isinstance(s, dict):
                    sid = s.get("sessionId") or s.get("id")
                    headless = s.get("headless")
                    if sid:
                        ids.append((sid, headless))
            # 优先复用旧 SID（若桌面客户端恢复同一 ID），否则选非 headless 会话
            for sid, hl in ids:
                if sid == OLD_SID:
                    new_sid = sid
                    break
            if not new_sid:
                for sid, hl in ids:
                    if not hl:
                        new_sid = sid
                        break
            if not new_sid and ids:
                new_sid = ids[0][0]
            if new_sid:
                # 测试 invoke 是否可用
                r = executor.invoke(new_sid, "return 1+1;", timeout_ms=15000)
                if r.get("ok"):
                    log(f"session ready: {new_sid} (after {attempt+1} polls)")
                    break
    except Exception as e:
        log(f"poll {attempt} list_sessions err: {e}")

if not new_sid:
    log("ERROR: could not find ready EDA session; aborting session restore (training report still on disk)")
    (ROOT / "runs/post_train_resume_report.json").write_text(json.dumps({"ok": False, "reason": "no_session"}, ensure_ascii=False), encoding="utf-8")
    sys.exit(1)

# 3) 同步 SID 常量（确保 worker PROTECT_SID 与 batch_v4_pro 一致）
if new_sid != OLD_SID:
    for rel in ["scratch/night_board_ops.py", "scratch/night_dataset_worker.py", "scratch/batch_v4_pro.py"]:
        fp = ROOT / rel
        txt = fp.read_text(encoding="utf-8")
        if OLD_SID in txt:
            fp.write_text(txt.replace(OLD_SID, new_sid), encoding="utf-8")
            log(f"updated SID in {rel}")

# 4) 打开项目并激活 PCB2（重试直到文档可用）
ok_open = False
for i in range(8):
    try:
        r = executor.invoke(new_sid, f"""
try {{ await eda.dmt_Project.openProject('{PROJ_UUID}'); }} catch(e) {{}}
await new Promise(r=>setTimeout(r,3000));
let opened = false;
try {{ opened = await eda.dmt_EditorControl.openDocument('{PCB_UUID}'); }} catch(e) {{}}
try {{ await eda.dmt_EditorControl.activateDocument('{PCB_UUID}'); }} catch(e) {{}}
await new Promise(r=>setTimeout(r,2000));
return {{opened, active: (await eda.dmt_EditorControl.getActiveDocumentInfo?.() || null)}};
""", timeout_ms=60000)
        log(f"open project try {i}: ok={r.get('ok')} val={str(r.get('value'))[:160]}")
        if r.get("ok"):
            ok_open = True
            break
    except Exception as e:
        log(f"open project try {i} err: {e}")
    time.sleep(10)

# 5) 恢复最优画布（带闭环缝合孔）并保存，随后重启通宵总控
restore_res = None
try:
    sys.path.insert(0, str(ROOT / "scratch"))
    import importlib
    import night_board_ops as nb
    importlib.reload(nb)
    restore_res = nb.restore_best_board("post_train_resume")
    log(f"restore_best_board result: {str(restore_res)[:300]}")
except Exception as e:
    log(f"restore_best_board err (master will retry on startup): {e}")

(ROOT / "scratch/STOP_OVERNIGHT.flag").unlink(missing_ok=True)
subprocess.Popen([
    sys.executable, str(ROOT / "scratch/launch_overnight.py")
], cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
log("relaunched overnight_master via launch_overnight.py")

summary = {
    "ok": True, "sessionId": new_sid, "projectOpened": ok_open,
    "trainingReportExists": rep_path.exists(),
    "trainingSummary": json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.exists() else None,
    "restoredBestBoard": restore_res,
}
(ROOT / "runs/post_train_resume_report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
log("post-train resume finished successfully")
