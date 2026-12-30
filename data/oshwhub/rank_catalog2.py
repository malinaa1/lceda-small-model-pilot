import glob, json, os, csv
from collections import Counter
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
            "uuid": uid, "name": (it.get("name") or "").replace("\n"," ").strip(),
            "owner": (it.get("owner") or {}).get("username",""),
            "tags": ",".join(it.get("tags") or []),
            "star": c.get("star",0), "like": c.get("like",0), "views": c.get("views",0),
            "comments": it.get("comments_count",0), "grade": it.get("grade",0),
            "updated": (it.get("updated_at") or "")[:10],
            "intro": (it.get("introduction") or "").replace("\n"," ")[:160],
            "thumb": it.get("thumb",""),
        })

CATS = [
 ("电源", ["电源","dcdc","dc-dc","开关电源","ldo","降压","升压","稳压","buck","boost","功率","逆变","变压器","供电","ac-dc","pfc","恒流"]),
 ("充电", ["充电","充电宝","快充","pd","qc","无线充","电池","锂电","powerbank","typec","type-c","移动电源"]),
 ("电机", ["电机","无刷","foc","舵机","步进","h桥","电调","旋钮","空心杯","减速","编码器"]),
 ("开发板", ["开发板","核心板","fpga","rk3","esp32","stm32","msp","k230","底板","stc","gd32","全志","树莓","nrf","atmega","arduino"]),
 ("射频", ["射频","rf","天线","433","2.4g","lora","对讲","sdr","nfc","蓝牙","wifi","无线","uhf","vhf"]),
 ("传感器", ["传感器","传感","温湿度","气压","雷达","毫米波","陀螺","imu","热成像","电流检测","霍尔","光敏"]),
 ("测量", ["示波","万用表","电子负载","功率计","电阻箱","信号源","频率计","测试仪","仪表","电流表","校准"]),
 ("显示音频", ["屏幕","lcd","oled","tft","墨水屏","数码管","音频","功放","hifi","dac","喇叭","麦克风","点阵"]),
 ("机器人", ["机器人","小车","机械臂","平衡","四轴","穿越机","飞控","无人机","云台","轮腿","底盘"]),
 ("输入外设", ["键盘","鼠标","手柄","旋钮屏","编码旋钮","触摸板","按键","摇杆","hid"]),
 ("工具电源类", ["焊台","烙铁","热风枪","加热台","电源板","测试夹具"]),
]
def classify(r):
    tags = r["tags"].lower(); name = r["name"].lower(); intro = r["intro"].lower()
    scores = Counter()
    for cat, kws in CATS:
        for k in kws:
            if k in tags: scores[cat] += 6
            elif k in name: scores[cat] += 4
            elif k in intro: scores[cat] += 1
    if not scores: return "其他"
    return scores.most_common(1)[0][0]
for r in rows:
    r["cat"] = classify(r)
    r["score"] = r["star"]*3 + r["like"]*2 + r["views"]//1000 + r["comments"]
with open("catalog_ranked.csv","w",encoding="utf-8-sig",newline="") as fp:
    w=csv.DictWriter(fp, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
cnt=Counter(r["cat"] for r in rows)
print("总计", len(rows), " 其他占比 %.1f%%" % (100*cnt["其他"]/len(rows)))
for k,v in cnt.most_common(): print(f"{k:10s}{v:5d}")
# 抽样：电源/充电/电机/射频/机器人/测量/传感器 全取；开发板取热度前80；显示音频取前20；输入外设/工具类取前20
want = {}
for k,v in cnt.items(): want[k]=v
take = {"电源":10**9,"充电":10**9,"电机":10**9,"射频":10**9,"机器人":10**9,"测量":10**9,"传感器":10**9,"开发板":80,"显示音频":20,"输入外设":20,"工具电源类":20,"其他":0}
picked=[]
for k,lim in take.items():
    sub=sorted([r for r in rows if r["cat"]==k], key=lambda z:-z["score"])[:lim]
    picked+=sub
with open("sample_400.csv","w",encoding="utf-8-sig",newline="") as fp:
    w=csv.DictWriter(fp, fieldnames=["uuid","name","cat","star","score","intro"]); w.writeheader()
    for r in picked: w.writerow({k:r[k] for k in ["uuid","name","cat","star","score","intro"]})
print("抽样数:", len(picked))
