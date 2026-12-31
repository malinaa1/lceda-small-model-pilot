"""数据泄漏与质量检查（v5）：板级切分、重复、holdout 命中、答案泄漏。"""
import json, hashlib, re
from pathlib import Path
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
SFT = ROOT / "data" / "sft_v5"


def norm(s):
    return re.sub(r"\s+", "", s or "")


def load(path):
    out = []
    if path.exists():
        for ln in path.open(encoding="utf-8"):
            if ln.strip():
                out.append(json.loads(ln))
    return out


def main():
    tr = load(SFT / "train.jsonl")
    va = load(SFT / "val.jsonl")
    issues = []

    # 1) 板级切分：同 board_uuid 不能跨 train/val
    tr_u = {r.get("board_uuid") for r in tr if r.get("board_uuid")}
    va_u = {r.get("board_uuid") for r in va if r.get("board_uuid")}
    overlap = tr_u & va_u
    if overlap:
        issues.append(f"板级泄漏：{len(overlap)} 个 board_uuid 同时出现在 train/val")

    # 2) 重复 id / prompt
    ids = [r["id"] for r in tr + va]
    dup_id = [k for k, v in Counter(ids).items() if v > 1]
    if dup_id:
        issues.append(f"重复 id：{len(dup_id)}")

    def qtext(r):
        c = r["messages"][1]["content"]
        if isinstance(c, list):
            return " ".join(x.get("text", "") for x in c if isinstance(x, dict))
        return str(c)

    ph = defaultdict(list)
    for r in tr + va:
        ph[hashlib.sha1(norm(qtext(r)).encode()).hexdigest()].append(r["id"])
    dup_q = [v for v in ph.values() if len(v) > 1]
    if dup_q:
        issues.append(f"重复 prompt：{len(dup_q)} 组")

    # 3) holdout 命中（v2/v3 题目 instruction 精确或高相似命中 train）
    hold = []
    for hp in [ROOT / "eval/harness_pack_v2/holdout_tasks_v2.json", ROOT / "eval/harness_pack_v3/holdout_tasks_v3.json"]:
        if hp.exists():
            d = json.loads(hp.read_text(encoding="utf-8"))
            for t in d.get("tasks", []):
                hold.append(t.get("instruction", ""))
    hold_norm = {norm(h) for h in hold if h}
    hit = [qtext(r) for r in tr + va if norm(qtext(r)) in hold_norm]
    if hit:
        issues.append(f"holdout 题面命中训练集：{len(hit)} 条")

    # 4) 答案泄漏：assistant 答案若为长文本，不应原样出现在 prompt 中
    leak = 0
    for r in tr + va:
        q = qtext(r)
        a = r["messages"][-1]["content"]
        if isinstance(a, str) and len(a) > 12 and a in q:
            leak += 1
    if leak:
        issues.append(f"答案字符串出现在 prompt：{leak} 条")

    # 5) 前缀/标签完整性
    bad_sys = 0
    for r in tr + va:
        sys_c = r["messages"][0]["content"]
        if not sys_c.startswith("[TASK:"):
            bad_sys += 1
    if bad_sys:
        issues.append(f"缺 [TASK:] 前缀：{bad_sys} 条")

    # 6) 分层统计
    def stat(rows):
        c = Counter(r["task_type"] for r in rows)
        return dict(c)

    rep = {
        "train": len(tr), "val": len(va),
        "train_by_type": stat(tr), "val_by_type": stat(va),
        "train_boards": len(tr_u), "val_boards": len(va_u),
        "board_overlap": len(overlap),
        "issues": issues or ["PASS: 无问题"],
    }
    (ROOT / "reports" / "leak_check_v5.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    md = ["# leak_check_v5 检查报告", "",
          f"- train {rep['train']} 条 / val {rep['val']} 条",
          f"- train 板 {rep['train_boards']} / val 板 {rep['val_boards']}，板重叠 {rep['board_overlap']}",
          f"- train 类型：{rep['train_by_type']}",
          f"- val 类型：{rep['val_by_type']}", "",
          "## 结论", ""]
    md += [f"- {x}" for x in rep["issues"]]
    (ROOT / "reports" / "leak_check_v5.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(rep, ensure_ascii=False))


if __name__ == "__main__":
    main()
