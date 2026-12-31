"""把 slices_v4.jsonl 转成 SFT 对话样本(jsonl)并统计长度/配比（CPU-only）。

输出：
- data/oshwhub/sft_v4.jsonl   （messages: system/user/assistant）
- reports/sft_stats_v4.md/.json
估算 token：中英混合按 1.5 字符≈1 token 粗估，max_len 1280 截断风险据此判断。
"""
import json, collections
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "oshwhub"
MAX_LEN = 1280
CH_PER_TOK = 1.5

SYS = "你是嘉立创EDA专业版PCB设计助手，只输出确定的结论，数据以给定板级指纹与网表为准。"

def main():
    src = DATA / "slices_v4.jsonl"
    dst = DATA / "sft_v4.jsonl"
    by_kind = collections.Counter()
    trunc = collections.Counter()
    lens = collections.defaultdict(list)
    total = 0
    with open(src, encoding="utf-8") as f, open(dst, "w", encoding="utf-8") as o:
        for ln in f:
            ln = ln.strip()
            if not ln:
                continue
            r = json.loads(ln)
            kind = r["kind"]
            q = r["q"]
            a = r["a"]
            if not isinstance(a, str):
                a = json.dumps(a, ensure_ascii=False)
            msgs = [
                {"role": "system", "content": SYS},
                {"role": "user", "content": q},
                {"role": "assistant", "content": a},
            ]
            o.write(json.dumps({"messages": msgs, "kind": kind, "uuid": r.get("uuid")}, ensure_ascii=False) + "\n")
            by_kind[kind] += 1
            total += 1
            nchar = sum(len(m["content"]) for m in msgs)
            toks = int(nchar / CH_PER_TOK)
            lens[kind].append(toks)
            if toks > MAX_LEN:
                trunc[kind] += 1
    rep = {"total": total, "max_len": MAX_LEN, "by_kind": dict(by_kind),
           "over_max_len": dict(trunc),
           "p50_tokens": {k: sorted(v)[len(v)//2] for k, v in lens.items()},
           "max_tokens": {k: max(v) for k, v in lens.items()}}
    (ROOT / "reports" / "sft_stats_v4.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    md = ["# SFT 切片统计（slices_v4 → sft_v4）", "",
          f"- 总样本：**{total}**",
          f"- max_len 估计：{MAX_LEN} tokens（粗估 {CH_PER_TOK} 字符/token）", "",
          "| kind | 条数 | p50 tokens | max tokens | 超 max_len |",
          "|---|---|---|---|---|"]
    for k in by_kind:
        md.append(f"| {k} | {by_kind[k]} | {rep['p50_tokens'][k]} | {rep['max_tokens'][k]} | {trunc.get(k,0)} |")
    (ROOT / "reports" / "sft_stats_v4.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
