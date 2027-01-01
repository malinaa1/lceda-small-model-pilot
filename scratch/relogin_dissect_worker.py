# -*- coding: utf-8 -*-
"""用「已登录桌面会话」重审补跑夜间失败队列（不依赖被 418 风控的网页搜索 API）。

安全约束：
  - 只通过 openProject + pcb_stats_v4b.js（纯 getAll 只读）读取，绝不 save 外来工程；
  - 每块剖解完关闭除目标 PCB2 所属工程以外的其它打开文档，避免标签页堆积吃内存；
  - 最后强制 activateDocument 回到 PCB2（5be1cfaad4a014bb）；
  - 可用物理内存 < 2.2GB 时暂停 30s；遇“尚未登录”连续出现时退避 5 分钟（登录态若失效不空转）；
  - 每新增 100 块成功自动写统计快照到 reports/dissect_100_snapshots.md / .json；
  - 结果写 data/oshwhub/fingerprints_relogin.jsonl（新文件，不污染旧成果）。
"""
import ctypes
import glob
import json
import subprocess
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
import sys
sys.path.insert(0, str(ROOT))
from actions import executor

SID = "ddadad08-66b8-4fd4-baeb-df779ab0c84a"
PCB2_UUID = "5be1cfaad4a014bb"
PROJ_UUID = "86a0659a9e4d44cca9e0c584dc86041e"

OPEN_JS = (ROOT / "actions/scripts/open_project.js").read_text(encoding="utf-8")
STATS_JS = (ROOT / "scratch/pcb_stats_v4b.js").read_text(encoding="utf-8")

OUT = ROOT / "data/oshwhub/fingerprints_relogin.jsonl"
STILL_FAILED = ROOT / "data/oshwhub/relogin_still_failed.json"
STATUS = ROOT / "reports/relogin_worker_status.json"
SNAP_MD = ROOT / "reports/dissect_100_snapshots.md"
SNAP_JSON = ROOT / "reports/dissect_100_snapshots.json"
STOP_FLAG = ROOT / "scratch/STOP_RELOGIN.flag"

# 已存在 ok uuid 全集（含本次新产出，防止重启重复写）
ok_uuids = set()
for p in glob.glob(str(ROOT / "data/oshwhub/fingerprints*.jsonl")):
    for line in Path(p).open(encoding="utf-8"):
        try:
            o = json.loads(line)
            if o.get("ok") and o.get("uuid"):
                ok_uuids.add(o["uuid"])
        except Exception:
            pass

raw_q = json.loads((ROOT / "data/oshwhub/overnight_failed_queue.json").read_text(encoding="utf-8"))
# 线1新增：优先跑从未剖解的专业版工程（56块高多层/开发板候选置顶），再接原失败队列
prio_p = ROOT / "data/oshwhub/priority_pro_untried_queue.json"
prio_q = json.loads(prio_p.read_text(encoding="utf-8")) if prio_p.exists() else []
merged_raw = prio_q + raw_q
seen_q = set()
queue = []
for x in merged_raw:
    u = x.get("uuid")
    if u and u not in seen_q and u not in ok_uuids:
        seen_q.add(u)
        queue.append(x)


def avail_ram_gb():
    class M(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    m = M()
    m.dwLength = ctypes.sizeof(M)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.ullAvailPhys / (1024 ** 3)


# 清理当前已打开的非 PCB2 所属文档（用工程信息定位外来 board/schematic 文档 uuid）
CLOSE_OTHERS_JS = f"""
const targetUuid = '{PCB2_UUID}';
const closed = [];
try {{
  const info = JSON.parse(JSON.stringify(await eda.dmt_Project.getCurrentProjectInfo() || {{}}));
  const keep = new Set([targetUuid]);
  for (const b of (info.data || [])) {{
    if (b.pcb && b.pcb.uuid) keep.add(b.pcb.uuid);
    const sc = b.schematic || {{}};
    for (const pg of (sc.page || [])) if (pg.uuid) keep.add(pg.uuid);
  }}
  // 若当前项目不是目标项目（openProject 刚切过去），直接用编辑器 API 列出所有打开的 tab 再关掉非 PCB2 的
  const openDocs = await (eda.dmt_EditorControl.getAllDocumentsInfo ? eda.dmt_EditorControl.getAllDocumentsInfo() : []) || [];
  for (const d of openDocs) {{
    const du = (typeof d === 'string') ? d : (d.uuid || d.documentUuid);
    if (du && du !== targetUuid) {{
      try {{ await eda.dmt_EditorControl.closeDocument(du); closed.push(du); }} catch(e) {{}}
    }}
  }}
}} catch(e) {{}}
try {{ await eda.dmt_EditorControl.activateDocument(targetUuid); }} catch(e) {{}}
return closed;
"""


def safe_invoke(sid, code, args=None, timeout_ms=60000):
    """用 Popen 文件重定向 + 超时 taskkill /F /T 杀整棵 CLI 树执行 invoke，杜绝 subprocess.run 超时管道 EOF 永久阻塞。"""
    with tempfile.TemporaryDirectory(prefix="safe_inv_") as tmp:
        cf = Path(tmp) / "code.js"
        out_p = Path(tmp) / "out.txt"
        err_p = Path(tmp) / "err.txt"
        cf.write_text(code, encoding="utf-8")
        cmd = [executor._exe(), "invoke", "--session", sid, "--code-file", str(cf), "--timeout", str(timeout_ms)]
        if args:
            cmd += ["--args", json.dumps(args, ensure_ascii=False)]
        with open(out_p, "w", encoding="utf-8") as fo, open(err_p, "w", encoding="utf-8") as fe:
            p = subprocess.Popen(cmd, stdout=fo, stderr=fe, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
            deadline = time.time() + timeout_ms / 1000.0 + 8.0
            while time.time() < deadline:
                rc = p.poll()
                if rc is not None:
                    break
                time.sleep(0.4)
            if p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, timeout=15)
                return {"ok": False, "error": {"code": "TIMEOUT_KILLED_TREE", "message": f"safe_invoke killed tree after {timeout_ms}ms"}}
        out_txt = out_p.read_text(encoding="utf-8", errors="replace").strip()
        try:
            d = json.loads(out_txt)
            if not d.get("ok") and "error" not in d:
                d["error"] = {"code": "CLI_ERR", "message": err_p.read_text(encoding="utf-8", errors="replace")[:200]}
            return d
        except Exception:
            return {"ok": False, "error": {"code": "PARSE_FAIL", "message": out_txt[:180]}}


def cleanup_tabs():
    try:
        safe_invoke(SID, CLOSE_OTHERS_JS, timeout_ms=15000)
    except Exception:
        pass
    try:
        safe_invoke(SID, f"try {{ await eda.dmt_EditorControl.activateDocument('{PCB2_UUID}'); }} catch(e) {{}} return 1;", timeout_ms=10000)
    except Exception:
        pass


def write_status(done, ok_new, failed_now, last_item=None):
    STATUS.write_text(json.dumps({
        "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
        "queueTotal": len(queue),
        "processedThisRun": done,
        "newOkThisRun": ok_new,
        "newFailThisRun": failed_now,
        "remainingThisRun": max(0, len(queue) - done),
        "avgSecPerBoard": round(SUM_SEC[0] / max(1, done), 1),
        "lastItem": last_item,
    }, ensure_ascii=False, indent=2), encoding="utf-8")


SUM_SEC = [0.0]


def stat_100_block(recs_all):
    # 汇总夜间新文件 + relogin 新文件的全部 ok 块，每跨 100 写一次快照
    all_ok = []
    for p in [ROOT / "data/oshwhub/fingerprints_overnight.jsonl", OUT]:
        if p.exists():
            for l in p.open(encoding="utf-8"):
                try:
                    o = json.loads(l)
                    if o.get("ok"):
                        all_ok.append(o)
                except Exception:
                    pass
    n = len(all_ok)
    buckets = (n // 100) * 100
    prev = json.loads(SNAP_JSON.read_text(encoding="utf-8")) if SNAP_JSON.exists() else []
    recorded = {s.get("sampleScopeMax") for s in prev}
    if buckets and buckets not in recorded:
        sub = all_ok[:buckets]
        tr = sorted(x.get("tracks", 0) for x in sub)
        vi = sorted(x.get("vias", 0) for x in sub)
        sc = sorted(x.get("sch_components", 0) or 0 for x in sub)
        layers = Counter(str(x.get("copper_layers")) for x in sub)
        has_net = sum(1 for x in sub if (x.get("netlist_bytes") or 0) > 0)
        entry = {
            "sampleScopeMax": buckets, "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "tracksMedian": tr[len(tr) // 2], "viasMedian": vi[len(vi) // 2],
            "schCompMedian": sc[len(sc) // 2], "netlistRate": round(has_net * 100.0 / len(sub), 1),
            "layersDist": dict(layers),
        }
        prev.append(entry)
        SNAP_JSON.write_text(json.dumps(prev, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = ["# 夜间新增样本每 100 块自动统计快照\n",
                 "| 覆盖样本数 | 时间 | 走线中位 | 过孔中位 | 网表元件中位 | 含网表率% | 铜层分布 |",
                 "|---|---|---|---|---|---|---|"]
        for e in prev:
            lines.append(f"| {e['sampleScopeMax']} | {e['ts']} | {e['tracksMedian']} | {e['viasMedian']} | {e['schCompMedian']} | {e['netlistRate']} | {e['layersDist']} |")
        SNAP_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


still_failed = []
processed = ok_cnt = fail_cnt = consec_login_err = 0
cleanup_tabs()
write_status(0, 0, 0)

for item in queue:
    if STOP_FLAG.exists():
        break
    while avail_ram_gb() < 2.2:
        cleanup_tabs()
        time.sleep(30)
    u = item["uuid"]
    t0 = time.time()
    rec = {"uuid": u, "name": item.get("name"), "cat": "relogin_retry"}

    def attempt_once():
        rec = {"uuid": u, "name": item.get("name"), "cat": "relogin_retry"}
        try:
            r1 = safe_invoke(SID, OPEN_JS, {"project_uuid": u}, timeout_ms=75000)
            time.sleep(2.5)
            if not r1.get("ok"):
                rec.update({"ok": False, "stage": "open", "err": str(r1.get("error"))[:140]})
            else:
                stats_js_now = (ROOT / "scratch/pcb_stats_v4b.js").read_text(encoding="utf-8")
                r2 = safe_invoke(SID, stats_js_now, None, timeout_ms=60000)
                val = r2.get("value") or {}
                s = val.get("stats")
                nt = val.get("net") or {}
                if val.get("stage") == "no_pcb":
                    if nt.get("components"):
                        rec.update({"ok": True, "sch_only": True, "stage": "sch_only",
                                    "sch_components": nt.get("components"), "sch_nets": nt.get("nets"),
                                    "sch_pages": nt.get("sch_pages"), "netlist_bytes": nt.get("bytes"),
                                    "netlist_ver": nt.get("version")})
                    else:
                        rec.update({"ok": False, "stage": "no_pcb_no_net", "err": str(val.get("err_sch"))[:120]})
                elif r2.get("ok") and s:
                    rec.update(s)
                    rec.update({"uuid": u, "name": item.get("name"), "cat": "relogin_retry", "ok": True, "pcb_uuid": val.get("picked")})
                    rec["sch_components"] = nt.get("components")
                    rec["sch_nets"] = nt.get("nets")
                    rec["sch_pages"] = nt.get("sch_pages")
                    rec["netlist_bytes"] = nt.get("bytes")
                else:
                    rec.update({"ok": False, "stage": "stats", "err": str(r2.get("error") or val)[:140]})
        except Exception as e:
            rec.update({"ok": False, "stage": "exception", "err": str(e)[:140]})
        finally:
            cleanup_tabs()
        return rec

    for attempt in range(2):
        rec = attempt_once()
        if rec.get("ok") or "尚未登录" in str(rec.get("err", "")):
            break
        # SyntaxError/超时/云端未加载完等瞬时错误：关闭标签后等 5s 重试
        cleanup_tabs()
        time.sleep(5)

    rec["attempts"] = attempt + 1
    sec = round(time.time() - t0, 1)
    rec["sec"] = sec
    rec["reloginTs"] = time.strftime("%Y-%m-%d %H:%M:%S")
    processed += 1
    SUM_SEC[0] += sec

    err_str = str(rec.get("err", ""))
    if "尚未登录" in err_str:
        consec_login_err += 1
    else:
        consec_login_err = 0

    with OUT.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    if rec.get("ok"):
        ok_cnt += 1
        ok_uuids.add(u)
    else:
        fail_cnt += 1
        still_failed.append(rec)
        STILL_FAILED.write_text(json.dumps(still_failed, ensure_ascii=False, indent=2), encoding="utf-8")

    write_status(processed, ok_cnt, fail_cnt, {"name": item.get("name"), "ok": rec.get("ok"), "tracks": rec.get("tracks"), "sec": sec, "reachedTargetStop": False})

    # 达标即停：全局按 uuid 去重 ok=True 工程总数达到 1020 块，自动停止后续补跑
    if processed % 3 == 0:
        uniq = set()
        for gp in glob.glob(str(ROOT / "data/oshwhub/fingerprints*.jsonl")):
            for gl in Path(gp).open(encoding="utf-8"):
                try:
                    go = json.loads(gl)
                    if go.get("ok") and go.get("uuid"):
                        uniq.add(go["uuid"])
                except Exception:
                    pass
        if len(uniq) >= 1020:
            STATUS.write_text(json.dumps({
                "ts": time.strftime("%Y-%m-%d %H:%M:%S"), "stoppedReason": "reached_1020_unique_ok_target",
                "globalUniqueOk": len(uniq), "processedThisRun": processed, "newOkThisRun": ok_cnt,
            }, ensure_ascii=False, indent=2), encoding="utf-8")
            break

    if ok_cnt > 0 and ok_cnt % 100 == 0:
        stat_100_block(None)

    # 登录态失效退避保护：连续 8 块“尚未登录”说明桌面登录也掉了，休眠 5 分钟再试
    if consec_login_err >= 8:
        time.sleep(300)
        consec_login_err = 0

    # 防过密集群请求：每块额外间隔 2 秒
    time.sleep(2)

cleanup_tabs()
write_status(processed, ok_cnt, fail_cnt, {"done": True})
