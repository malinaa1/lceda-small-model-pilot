# -*- coding: utf-8 -*-
"""夜间开源工程扩容与全量剖解 worker（独立后台进程，走 lceda-pro CLI + 独立 headless 会话）。

安全护栏：
- 只读 openProject 剖解专业版工程，不向用户账号发起克隆/写工程操作。
- 任何 session close 都严格跳过 PROTECT_SID（用户可见桌面会话 e5d77ea3-...）。
- 可用物理内存 < 2.2GB 时暂停等待，绝不吃爆 16G 内存。
- 权限失败工程单独记入 overnight_failed_queue.json 留待权限恢复后补跑，不阻塞、不无限重试。
- 每完成 100 块成功剖解自动写统计快照到 reports/dissect_100_snapshots.md / .json。
- 支持断点续跑（按 fingerprints_overnight.jsonl 已 ok 或已失败的 uuid 跳过）。
"""
from __future__ import annotations

import ctypes
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scratch"))

DATA_DIR = ROOT / "data" / "oshwhub"
OUT_NIGHT = DATA_DIR / "fingerprints_overnight.jsonl"
Q_PRO = DATA_DIR / "night_pro_queue.json"
Q_STD = DATA_DIR / "night_std_queue.json"
Q_UNKNOWN = DATA_DIR / "night_unknown_queue.json"
FAILED_Q = DATA_DIR / "overnight_failed_queue.json"
SEEN_SLUGS = DATA_DIR / "night_seen_slugs.json"
CURSOR_FILE = DATA_DIR / "explore_page_cursor.txt"
HEARTBEAT = ROOT / "reports" / "night_dataset_heartbeat.json"
SNAP_MD = ROOT / "reports" / "dissect_100_snapshots.md"
SNAP_JSON = ROOT / "reports" / "dissect_100_snapshots.json"
STOP_FLAG = ROOT / "scratch" / "STOP_OVERNIGHT.flag"
STATUS_JSON = ROOT / "reports" / "night_dataset_status.json"

PROTECT_SID = "ddadad08-66b8-4fd4-baeb-df779ab0c84a"
H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36"}
SLUG_RE = re.compile(r'href="https://oshwhub\.com/([^"?#]+/[^"?#]+)"')
BAD_PREFIX = {"explore", "user", "login", "signup", "article", "blog", "competition", "activity",
              "group", "edu", "about", "videos", "help", "api", "_next", "course", "courses", "index.php", "search"}
UUID_RE = re.compile(r'"data":\{"uuid":"([0-9a-f]{32})","name":"([^"]{1,80})","path":"([^"]{1,120})"')
KIND_RE = re.compile(r'detail_(std|pro)__\w+">([^<]+)<')


def free_mem_gb() -> float:
    class MEMSTAT(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
    st = MEMSTAT()
    st.dwLength = ctypes.sizeof(MEMSTAT)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st))
    return st.ullAvailPhys / (1024 ** 3)


def wait_for_mem(min_gb: float = 2.2, tag: str = ""):
    waited = 0
    while free_mem_gb() < min_gb:
        if STOP_FLAG.exists():
            return
        if waited == 0 or waited % 180 == 0:
            print(f"[{time.strftime('%H:%M:%S')}] 可用内存 {free_mem_gb():.2f}GB < {min_gb}GB，暂停{tag}等待...", flush=True)
        time.sleep(30)
        waited += 30


def read_json_list(p: Path) -> list:
    if not p.exists():
        return []
    try:
        v = json.loads(p.read_text(encoding="utf-8"))
        return v if isinstance(v, list) else []
    except Exception:
        return []


def write_json(p: Path, v):
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def all_known_uuids() -> set[str]:
    known = set()
    for fp in DATA_DIR.glob("fingerprints*.jsonl"):
        for ln in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(ln)
                if r.get("uuid"):
                    known.add(r["uuid"])
            except Exception:
                pass
    return known


def parse_detail(slug: str) -> dict | None:
    try:
        r = requests.get(f"https://oshwhub.com/{slug}", headers=H, timeout=15)
        t = r.text.replace('\\"', '"')
        m = UUID_RE.search(t)
        if not m:
            return None
        u, name, path = m.group(1), m.group(2), m.group(3)
        mk = KIND_RE.search(r.text)
        kind = mk.group(2).strip() if mk else "unknown"
        return {"uuid": u, "name": name, "path": path, "slug": slug, "kind": kind}
    except Exception:
        return None


def write_heartbeat(**kw):
    base = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "epoch": time.time(), "freeMemGB": round(free_mem_gb(), 2)}
    base.update(kw)
    tmp = HEARTBEAT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(base, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(HEARTBEAT)


KEYWORDS = [
    "STM32", "ESP32", "Arduino", "CH32", "51单片机", "Type-C", "PD充电", "电源", "降压", "升压",
    "锂电池", "BMS", "充电器", "电机驱动", "步进电机", "舵机", "电调", "无刷电机", "BLDC", "FOC",
    "传感器", "温湿度", "陀螺仪", "加速度", "气压计", "超声波", "激光测距", "红外", "光电", "霍尔",
    "蓝牙", "WiFi", "LoRa", "4G", "NB-IoT", "Zigbee", "RFID", "NFC", "GPS", "北斗",
    "无人机", "飞控", "遥控", "航模", "小车", "机器人", "机械臂", "平衡车", "云台",
    "音频", "功放", "DAC", "ADC", "麦克风", "扬声器", "收音机", "对讲机", "蓝牙耳机",
    "示波器", "万用表", "信号发生器", "电源表", "功率计", "负载仪", "检测仪", "测试仪",
    "键盘", "鼠标", "机械键盘", "游戏手柄", "HDMI", "USB", "拓展坞", "集线器", "转接板",
    "LED", "RGB灯", "氛围灯", "台灯", "手电筒", "屏幕", "OLED", "TFT", "墨水屏",
    "继电器", "开关电源", "逆变器", "变压器", "稳压", "LDO", "运放", "隔离", "光耦", "485", "CAN",
    "K210", "树莓派", "全志", "瑞芯微", "GD32", "AT32", "N32", "STC", "PIC", "AVR",
]


def fetch_candidates(max_pages: int = 10) -> dict:
    """双通道公开 API 抓取：关键词搜索分页（origin 精确区分 pro/std） + 随机项目池补充。"""
    cursor_p = DATA_DIR / "search_api_cursor.json"
    cur = {"kwIdx": 0, "page": 1}
    if cursor_p.exists():
        try:
            cur = json.loads(cursor_p.read_text(encoding="utf-8"))
        except Exception:
            pass
    s = requests.Session()
    s.headers.update(dict(H, **{"Content-Type": "application/json", "Origin": "https://oshwhub.com", "Referer": "https://oshwhub.com/explore"}))

    known_u = all_known_uuids()
    pro_q = {x["uuid"]: x for x in read_json_list(Q_PRO)}
    std_q = {x["uuid"]: x for x in read_json_list(Q_STD)}
    unk_q = {x["uuid"]: x for x in read_json_list(Q_UNKNOWN)}
    failed_known = {x["uuid"] for x in read_json_list(FAILED_Q)}
    new_pro, new_std, new_unk = 0, 0, 0

    def absorb(d: dict):
        nonlocal new_pro, new_std, new_unk
        u = d.get("uuid")
        if not u or len(u) != 32:
            return
        if u in known_u or u in failed_known or u in pro_q or u in std_q or u in unk_q:
            return
        origin = d.get("origin") or "unknown"
        item = {"uuid": u, "name": d.get("name") or "", "path": d.get("path") or "", "kind": "专业版" if origin == "pro" else ("标准版" if origin == "std" else origin)}
        if origin == "pro":
            pro_q[u] = item
            new_pro += 1
        elif origin == "std":
            std_q[u] = item
            new_std += 1
        else:
            unk_q[u] = item
            new_unk += 1

    pages_left = max_pages
    while pages_left > 0 and not STOP_FLAG.exists():
        kw = KEYWORDS[cur["kwIdx"] % len(KEYWORDS)]
        pg = cur["page"]
        write_heartbeat(stage="api_search", keyword=kw, page=pg)
        try:
            r = s.post("https://oshwhub.com/api/search/data",
                       json={"type": "project", "keywords": kw, "category": "", "sort": 0, "page": pg, "pageSize": 40},
                       timeout=15)
            j = r.json()
            res = j.get("result") or {}
            lst = res.get("lists") or [] if isinstance(res, dict) else []
            for d in lst:
                absorb(d)
            total_page = res.get("totalPage") or 1 if isinstance(res, dict) else 1
            pg_next = pg + 1
            if not lst or pg_next > min(total_page, 25):
                # 当前关键词翻够或到头，换下一个关键词从第 1 页继续
                cur = {"kwIdx": (cur["kwIdx"] + 1) % len(KEYWORDS), "page": 1}
            else:
                cur = {"kwIdx": cur["kwIdx"], "page": pg_next}
            pages_left -= 1
            time.sleep(0.25)
        except Exception as e:
            print(f"[api_search] err {kw} p{pg}: {str(e)[:80]}", flush=True)
            cur = {"kwIdx": (cur["kwIdx"] + 1) % len(KEYWORDS), "page": 1}
            pages_left -= 1

    # 随机项目池补 4 次（约 40 个随机工程）
    for _ in range(4):
        if STOP_FLAG.exists():
            break
        try:
            rj = s.get("https://oshwhub.com/api/collections/random/projects", timeout=12).json()
            for d in rj.get("result") or []:
                absorb(d)
        except Exception:
            pass
        time.sleep(0.2)

    cursor_p.write_text(json.dumps(cur), encoding="utf-8")
    write_json(Q_PRO, list(pro_q.values()))
    write_json(Q_STD, list(std_q.values()))
    write_json(Q_UNKNOWN, list(unk_q.values()))
    print(f"[fetch] API双通道新增：专业版 {new_pro}、标准版 {new_std}、其它 {new_unk}；专业版待剖队列 {len(pro_q)}", flush=True)
    return {"newPro": new_pro, "newStd": new_std, "newUnknown": new_unk, "proQueueLen": len(pro_q)}


def stat_100_block(recs: list[dict]):
    """对已积累的 ok 记录按每 100 块写一份统计快照。"""
    oks = [r for r in recs if r.get("ok") and not r.get("sch_only")]
    snaps = json.loads(SNAP_JSON.read_text(encoding="utf-8")) if SNAP_JSON.exists() else []
    have = {s["batchIndex"] for s in snaps}
    n_batches = len(oks) // 100
    added = 0
    for bi in range(1, n_batches + 1):
        if bi in have:
            continue
        chunk = oks[(bi - 1) * 100:bi * 100]
        import statistics
        secs = [r.get("sec") for r in chunk if r.get("sec")]
        vias = [r.get("vias") or 0 for r in chunk]
        tracks = [r.get("tracks") or 0 for r in chunk]
        sch_c = [r.get("sch_components") or 0 for r in chunk]
        layers = Counter(str(r.get("copper_layers")) for r in chunk)
        cats = Counter(str(r.get("cat") or "?") for r in chunk).most_common(6)
        # 层叠/网表/图元覆盖统计
        has_sch = sum(1 for r in chunk if (r.get("sch_components") or 0) > 0)
        item = {
            "batchIndex": bi, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "count": len(chunk),
            "medianTracks": statistics.median(tracks) if tracks else 0,
            "medianVias": statistics.median(vias) if vias else 0,
            "medianSchComponents": statistics.median(sch_c) if sch_c else 0,
            "withNetlistPct": round(has_sch * 100 / len(chunk), 1),
            "layerDist": dict(layers), "topCats": cats,
            "meanSecPerBoard": round(sum(secs) / max(1, len(secs)), 1),
        }
        snaps.append(item)
        added += 1
        line = (f"| 夜批 #{bi} | {item['time']} | {item['count']} | {item['medianTracks']} | {item['medianVias']} | "
                f"{item['medianSchComponents']} | {item['withNetlistPct']}% | {item['meanSecPerBoard']}s | {item['layerDist']} |\n")
        if not SNAP_MD.exists():
            SNAP_MD.write_text("# 夜间全量剖解·每 100 块自动统计快照\n\n"
                               "| 批次 | 时间 | 样本数 | 走线中位 | 过孔中位 | 网表元件中位 | 含网表率 | 单块均耗时 | 铜层分布 |\n"
                               "|---|---|---|---|---|---|---|---|---|\n", encoding="utf-8")
        with open(SNAP_MD, "a", encoding="utf-8") as f:
            f.write(line)
    if added:
        write_json(SNAP_JSON, snaps)
        print(f"[stat100] 新增 {added} 个百块统计快照", flush=True)


def total_unique_ok_all_files() -> int:
    u = set()
    for fp in DATA_DIR.glob("fingerprints*.jsonl"):
        for ln in fp.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(ln)
                if r.get("ok"):
                    u.add(r["uuid"])
            except Exception:
                pass
    return len(u)


def deep_mining_pass():
    """候选枯竭/权限受限时的离线深挖：统计已入库工程师成品板规律，输出调参依据报告。"""
    recs = []
    seen = set()
    for fn in ("fingerprints_v4.jsonl", "fingerprints_std_v4.jsonl", "fingerprints_overnight.jsonl"):
        p = DATA_DIR / fn
        if not p.exists():
            continue
        for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(ln)
                if r.get("ok") and r["uuid"] not in seen:
                    seen.add(r["uuid"])
                    recs.append(r)
            except Exception:
                pass
    by_layer = {}
    for r in recs:
        L = str(r.get("copper_layers") or "?")
        by_layer.setdefault(L, []).append(r)
    import statistics
    lines = [f"# 开源工程师成品板规律深挖（自动生成 {time.strftime('%Y-%m-%d %H:%M:%S')}）",
             f"\n去重有效剖解样本：{len(recs)} 块（含原理图网表覆盖 {sum(1 for r in recs if (r.get('sch_components') or 0) > 0)} 块）\n",
             "| 铜层数 | 样本数 | 走线数中位 | 过孔数中位 | 网表元件中位 | 单块剖解秒中位 |", "|---|---|---|---|---|---|"]
    kb = {}
    for L, rs in sorted(by_layer.items()):
        tr = statistics.median([r.get("tracks") or 0 for r in rs])
        vi = statistics.median([r.get("vias") or 0 for r in rs])
        sc = statistics.median([r.get("sch_components") or 0 for r in rs])
        se = statistics.median([r.get("sec") or 0 for r in rs])
        lines.append(f"| {L} | {len(rs)} | {tr} | {vi} | {sc} | {se} |")
        kb[L] = {"count": len(rs), "medianTracks": tr, "medianVias": vi, "medianSchComp": sc}
    (ROOT / "reports" / "engineer_patterns_overnight.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_json(DATA_DIR / "engineer_patterns_overnight.json", kb)
    print(f"[mining] 完成已入库 {len(recs)} 块规律深挖报告", flush=True)
    return len(recs)


def main():
    import batch_v4_pro as b4

    # 确认保护会话常量一致
    assert b4.PROTECT_SID == PROTECT_SID

    recs = []
    done_uuids = set()
    if OUT_NIGHT.exists():
        for ln in OUT_NIGHT.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(ln)
                recs.append(r)
                done_uuids.add(r["uuid"])
            except Exception:
                pass
    night_ok = sum(1 for r in recs if r.get("ok"))

    n_sess, t_sess = 0, time.time()
    total_cycles = 0
    while not STOP_FLAG.exists():
        total_cycles += 1
        write_heartbeat(stage="cycle_start", cycle=total_cycles, nightOk=night_ok, totalUniqueOk=total_unique_ok_all_files())
        # 1. 补充专业版候选（若待剖队列 < 30 或本周期开头）
        pro_q = [x for x in read_json_list(Q_PRO) if x["uuid"] not in done_uuids]
        if len(pro_q) < 40:
            try:
                fetch_candidates(max_pages=20)
            except Exception as e:
                print(f"[main] fetch err {str(e)[:100]}", flush=True)
            pro_q = [x for x in read_json_list(Q_PRO) if x["uuid"] not in done_uuids]

        # 若专业版主队列空了，少量试 unknown 类型队列（试 20 个看看直开兼容性）
        use_unknown = False
        if not pro_q:
            unk_q = [x for x in read_json_list(Q_UNKNOWN) if x["uuid"] not in done_uuids]
            if unk_q:
                pro_q = unk_q[:20]
                use_unknown = True
                print(f"[main] 专业版明确队列已跑完，尝试 unknown 类型队列 {len(pro_q)} 个", flush=True)

        if not pro_q:
            deep_mining_pass()
            # 游标前进抓新一批候选，sleep 后重试
            try:
                fetch_candidates(max_pages=30)
            except Exception:
                pass
            for _ in range(6):
                if STOP_FLAG.exists():
                    break
                time.sleep(20)
            continue

        # 2. headless 会话准备
        if not b4.SID:
            b4.new_session()
            b4.warm()
        n_sess, t_sess = 0, time.time()
        recent_results = []

        with open(OUT_NIGHT, "a", encoding="utf-8") as fp:
            batch_target = 80 if not use_unknown else 20
            for i, x in enumerate(pro_q[:batch_target], 1):
                if STOP_FLAG.exists():
                    break
                wait_for_mem(min_gb=2.2, tag="dissect")
                uid, name = x["uuid"], x.get("name", "")
                write_heartbeat(stage="dissect", currentName=name, idx=i, batchTarget=min(batch_target, len(pro_q)),
                                nightOk=night_ok, totalUniqueOk=total_unique_ok_all_files())
                try:
                    rec = b4.dissect(uid, name, x.get("kind", ""))
                except Exception as e:
                    rec = {"uuid": uid, "name": name, "ok": False, "stage": "exception", "err": str(e)[:120]}
                if (not rec.get("ok")) and ("SESSION_DEAD" in str(rec.get("err")) or "尚未登录" in str(rec.get("err"))):
                    print("[night] 会话异常，重开 headless 会话重试一次", flush=True)
                    try:
                        b4.new_session()
                        b4.warm()
                    except Exception:
                        pass
                    try:
                        rec = b4.dissect(uid, name, x.get("kind", ""))
                    except Exception as e:
                        rec = {"uuid": uid, "name": name, "ok": False, "stage": "exception2", "err": str(e)[:120]}
                rec["dissectBatch"] = "overnight"
                fp.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fp.flush()
                recs.append(rec)
                done_uuids.add(uid)
                recent_results.append(bool(rec.get("ok")))
                if rec.get("ok"):
                    night_ok += 1
                else:
                    # 失败/权限受限队列留档（权限恢复后统一补跑）
                    fq = {r["uuid"]: r for r in read_json_list(FAILED_Q)}
                    fq[uid] = {"uuid": uid, "name": name, "stage": rec.get("stage"), "err": str(rec.get("err"))[:120], "ts": time.strftime("%Y-%m-%d %H:%M:%S")}
                    write_json(FAILED_Q, list(fq.values()))
                stat_100_block(recs)
                write_json(STATUS_JSON, {
                    "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "nightProcessed": len(recs), "nightOk": night_ok,
                    "totalUniqueOkAllFiles": total_unique_ok_all_files(),
                    "proQueueRemaining": len([q for q in read_json_list(Q_PRO) if q["uuid"] not in done_uuids]),
                    "failedQueueLen": len(read_json_list(FAILED_Q)),
                })
                print(f"[night {time.strftime('%H:%M:%S')}] {i}/{min(batch_target,len(pro_q))} ok={rec.get('ok')} "
                      f"{name[:20]} T={rec.get('tracks')} V={rec.get('vias')} L={rec.get('copper_layers')} "
                      f"SCH={rec.get('sch_components')} ({rec.get('sec')}s) 夜成功累计={night_ok}", flush=True)
                n_sess += 1
                if n_sess >= 6 or (time.time() - t_sess) > 360:
                    try:
                        b4.new_session()
                        b4.warm()
                    except Exception as e:
                        print(f"[night] new_session err {str(e)[:80]}", flush=True)
                    n_sess, t_sess = 0, time.time()

        # 如果这一批新专业版成功率极低（<10%），可能是账号权限限制或队列都是受限工程，做一次深挖歇 60s 再试下一批
        if len(recent_results) >= 20 and sum(recent_results) < len(recent_results) * 0.1:
            print("[night] 本批直开成功率过低，转入一轮离线规律深挖并等待 90s 后继续下一批候选", flush=True)
            deep_mining_pass()
            time.sleep(90)

    # 收到停止标志时清理自己开的 headless 会话（绝不碰 PROTECT_SID）
    try:
        if b4.SID and b4.SID != PROTECT_SID:
            import subprocess
            subprocess.run([b4.EXE, "session", "close", "--session", b4.SID], capture_output=True, timeout=20)
    except Exception:
        pass
    print("NIGHT_DATASET_WORKER_EXIT", flush=True)


if __name__ == "__main__":
    main()
