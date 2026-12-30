import glob, os, sys, json
sys.path.insert(0, r"D:\MOD\LCEDA-PILOT\data\oshwhub")
import epcb
from fingerprint import fingerprint
base = r"C:\Users\tandu\Documents\LCEDA-Pro\online-projects-backup"
picks = []
for d in os.listdir(base):
    zs = sorted(glob.glob(os.path.join(base, d, "*.zip")), key=os.path.getmtime, reverse=True)
    if zs: picks.append((d, zs[0]))
rows = []
for name, z in picks:
    try:
        g, pcb = epcb.from_backup(z)
        r = fingerprint(g, meta={"name": name})
        rows.append((name, g["copper_layers"], r["counts"]["components"], r["counts"]["tracks"], r["counts"]["vias"], r["counts"]["pours"], g["poured"], r["board"]["w_mm"], r["board"]["h_mm"], r["routing"]["angle_ok_ratio"], r["routing"]["turn_density_per_1k"], r["routing"]["avg_seg_len"], g["bad_lines"]))
    except Exception as e:
        rows.append((name, "ERR", str(e)[:50]))
print(f"{'board':34s}{'Cu':>3s}{'C':>5s}{'L':>7s}{'V':>6s}{'P':>4s}{'fills':>6s}{'Wmm':>7s}{'Hmm':>7s}{'45deg':>7s}{'turn':>7s}{'seg':>7s}{'bad':>4s}")
for r in rows:
    if r[1] == "ERR":
        print(f"{r[0][:33]:34s} ERR {r[2]}"); continue
    print(f"{r[0][:33]:34s}{r[1]:3d}{r[2]:5d}{r[3]:7d}{r[4]:6d}{r[5]:4d}{r[6]:6d}{r[7]:7.1f}{r[8]:7.1f}{r[9]:7.3f}{r[10]:7.2f}{r[11]:7.1f}{r[12]:4d}")
