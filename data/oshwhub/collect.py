"""批量把 data/oshwhub/*.epro2 变成指纹记录，落 fingerprints.jsonl 并打印对照表。

用法：
  python collect.py            # 扫当前目录所有 epro2
  python collect.py a.epro2 b.epro2
"""
import glob
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fingerprint  # noqa: E402


def main():
    args = sys.argv[1:] or sorted(glob.glob(os.path.join(HERE, "*.epro2")))
    out_path = os.path.join(HERE, "fingerprints.jsonl")
    rows, bad = [], []
    for p in args:
        name = os.path.basename(p)
        try:
            rec = fingerprint.from_epro2(p, meta={"file": name})
            rec["meta"]["name"] = name.replace("ProPrj_", "").rsplit("_", 1)[0] if name.startswith("ProPrj_") else name
            rows.append(rec)
        except Exception as e:
            bad.append((name, str(e)[:100]))
    with open(out_path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    hdr = f"{'board':30s} {'comp':>5s} {'trk':>5s} {'via':>5s} {'pour':>5s} {'w_mm':>6s} {'angOK':>6s} {'turn/1k':>8s} {'segAvg':>7s} {'via/in2':>8s}"
    print(hdr)
    print("-" * len(hdr))
    for r in rows:
        print(f"{r['meta']['name'][:30]:30s} {r['counts']['components']:5d} {r['counts']['tracks']:5d} "
              f"{r['counts']['vias']:5d} {r['counts']['pours']:5d} {r['board']['w_mm']:6.1f} "
              f"{r['routing']['angle_ok_ratio']:6.3f} {str(r['routing']['turn_density_per_1k']):>8s} "
              f"{str(r['routing']['avg_seg_len']):>7s} {str(r['vias']['density_per_in2']):>8s}")
    if bad:
        print("\n失败：")
        for n, e in bad:
            print(" ", n, e)
    print(f"\n写入 {out_path}（{len(rows)} 条）")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
