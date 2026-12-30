import glob, json, os, csv, re
from collections import Counter, defaultdict
files = sorted(glob.glob(os.path.join(os.environ["USERPROFILE"], "Downloads", "project*.json")))
rows, seen = [], set()
for f in files:
    j = json.load(open(f, encoding="utf-8"))
    for it in j.get("result", {}).get("lists", []):
        uid = it.get("uuid")
        if not uid or uid in seen: continue
        seen.add(uid)
        c = it.get("count") or {}
        rows.append({
            "uuid": uid,
            "name": (it.get("name") or "").replace("\n"," ").strip(),
            "owner": (it.get("owner") or {}).get("username",""),
            "tags": ",".join(it.get("tags") or []),
            "star": c.get("star",0), "like": c.get("like",0), "views": c.get("views",0),
            "comments": it.get("comments_count",0),
            "grade": it.get("grade",0),
            "updated": (it.get("updated_at") or "")[:10],
            "intro": (it.get("introduction") or "").replace("\n"," ")[:120],
        })

CATS = [
 ("电源", ["电源","DCDC","DC-DC","开关电源","LDO","降压","升压","稳压","可调电源","Buck","Boost","功率"]),
 ("充电", ["充电","充电宝","快充","PD","QC","无线充","电池"]),
 ("电机", ["电机","无刷","FOC","舵机","步进","驱动板","H桥","电调"]),
 ("开发板", ["开发板","核心板","FPGA","RK3","ESP32","STM32","MSP","K230","底板"]),
 ("射频", ["射频","RF","天线","433","2.4G","LoRa","对讲","SDR"]),
 ("传感器", ["传感器","传感","温湿度","气压","雷达","毫米波","陀螺","IMU"]),
 ("测量", ["示波","万用表","负载","功率计","表","测试","源表"]),
 ("显示音频", ["屏","LCD","OLED","TFT","音频","功放","HiFi","DAC"]),
 ("机器人", ["机器人","小车","机械臂","平衡","四轴","穿越机","飞控","无人机"]),
]
def cat(r):
    t = (r["name"] + " " + r["intro"] + " " + r["tags"]).lower()
    for name, kws in CATS:
        if any(k.lower() in t for k in kws): return name
    return "其他"
for r in rows:
    r["cat"] = cat(r)
    r["score"] = r["star"]*3 + r["like"]*2 + r["views"]//1000 + r["comments"]
with open("catalog_ranked.csv","w",encoding="utf-8-sig",newline="") as fp:
    w = csv.DictWriter(fp, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
cnt = Counter(r["cat"] for r in rows)
print("总计", len(rows))
for k,v in cnt.most_common():
    sub = [r for r in rows if r["cat"]==k]
    print(f"{k:8s}{v:5d}   头部: " + " / ".join(x["name"][:18] for x in sorted(sub,key=lambda z:-z["score"])[:2]))
print()
for k in ["电源","充电","电机","开发板","射频","机器人"]:
    sub = sorted([r for r in rows if r["cat"]!=None and r["cat"]==k], key=lambda z:-z["score"])[:6]
    print(f"== {k} 前6（按热度）: " + " | ".join(f'{x["name"][:16]}(★{x["star"]})' for x in sub))
