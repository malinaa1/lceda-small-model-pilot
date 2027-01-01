"""合并生成《外部公开题库 + 自出题库联合测评报告》（Markdown + JSON）。

输入：
- 外部公开题结果 reports/external_bench/{base,mix_v1,mix_v2,mix_v3}.json
- 内部 48 题结果 reports/eval_layered48_mix_v3.json（或旧版 eval_layered48_3way.json）
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
EXT_DIR = ROOT / "reports/external_bench"
TAGS = ["base", "mix_v1", "mix_v2", "mix_v3"]
LABELS = {"base": "底座 base（未微调）", "mix_v1": "mix_v1（第1轮）", "mix_v2": "mix_v2（第2轮）", "mix_v3": "mix_v3（第3轮）"}
BENCH_ORDER = ["PCB-Bench SCQ (ICLR2026)", "MMLU electrical_engineering", "CMMLU electrical_engineering (中文)", "BFCL v3 simple (工具调用)"]


def fmt(acc_dict):
    if not acc_dict:
        return "未测"
    return f"{acc_dict['pass']}/{acc_dict['n']} ({round(acc_dict['acc']*100, 2)}%)"


def main():
    ext = {}
    for t in TAGS:
        p = EXT_DIR / f"{t}.json"
        if p.exists():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if d.get("complete"):
                    ext[t] = d
            except Exception:
                pass

    def fmt_int(s_dict):
        if not s_dict:
            return "—"
        if "exactPass" in s_dict:
            return f"{s_dict['exactPass']}/{s_dict['n']} ({round(s_dict['exactRate']*100, 2)}%)"
        return fmt(s_dict)

    # 内部 48 题合并（优先 mix_v3 三方报告，mix_v1 从旧三方报告补齐）
    int48 = {}
    p_old = ROOT / "reports/eval_layered48_3way.json"
    if p_old.exists():
        ro = json.loads(p_old.read_text(encoding="utf-8"))
        old_res = ro.get("results", ro)
        for k, v in old_res.items():
            s = v.get("summary", {})
            int48[k] = {
                "all": s.get("all"), "cleanHoldout_35": s.get("cleanHoldout_35"),
                "L2": s.get("L2"), "L4": s.get("L4"), "L6+": s.get("L6+"),
            }
    p_new = ROOT / "reports/eval_layered48_mix_v3.json"
    if p_new.exists():
        r = json.loads(p_new.read_text(encoding="utf-8"))["results"]
        for k, v in r.items():
            s = v.get("summary", {})
            int48[k] = {
                "all": s.get("all"),
                "cleanHoldout_35": s.get("cleanHoldout_35") or s.get("cleanHoldout"),
                "L2": s.get("L2"), "L4": s.get("L4"), "L6+": s.get("L6+"),
            }

    lines = [
        "# 外部公开题库 + 自出题库联合测评报告\n",
        f"- 生成时间：{__import__('time').strftime('%Y-%m-%d %H:%M:%S')}",
        "- 测评动机：自出 48 题含大量项目私有字段名与自定义阈值（如 `viaDensityLevel`、0.25/0.5 分级），容易把“对齐私有格式/规则”误读成“PCB 能力变强”。因此引入独立的外部公开权威题库联合检验。",
        "- 统一协议：纯 GPU 离线、greedy（`do_sample=False`）、zero-shot；外部选择题统一英文/中文通用提示词（不带项目私有 `[TASK:KNOW]` 标记）、只输出选项字母；工具调用题只输出 JSON。\n",
        "## 一、外部公开题库成绩（权威外部尺子，与项目零重合）\n",
        "| 外部公开基准（来源） | " + " | ".join(LABELS[t] for t in TAGS) + " |",
        "|---|---:|---:|---:|---:|",
    ]
    for b in BENCH_ORDER:
        row = [f"{b}"]
        for t in TAGS:
            row.append(fmt(ext.get(t, {}).get("summary", {}).get(b)) if t in ext else "待跑")
        lines.append("| " + " | ".join(row) + " |")
    row_all = ["**外部题整体正确率**"]
    for t in TAGS:
        row_all.append(f"**{fmt(ext[t]['summary']['overall'])}**" if t in ext else "**待跑**")
    lines.append("| " + " | ".join(row_all) + " |")

    # BFCL 补充指标：函数名与参数 schema 合法率
    lines += ["\n### BFCL 工具调用细分（函数名匹配率 / 参数 Schema 合法率）\n",
              "| 模型 | 函数名匹配 | 参数 Schema 合法 |", "|---|---|---|"]
    for t in TAGS:
        s = ext.get(t, {}).get("summary", {}).get("BFCL v3 simple (工具调用)")
        if s:
            lines.append(f"| {LABELS[t]} | {round(s['nameMatchRate']*100,1)}% | {round(s['schemaOkRate']*100,1)}% |")

    lines += ["\n## 二、自出 48 题成绩（项目内部尺子）\n",
              "| 口径 | " + " | ".join(LABELS[t] for t in TAGS) + " |",
              "|---|---:|---:|---:|---:|"]
    for key, label in [("all", "全部 48 题"), ("cleanHoldout_35", "35 题干净留出（UUID 锁定未训练）"), ("L2", "L2 组 (16)"), ("L4", "L4 组 (16)"), ("L6+", "L6+ 组 (16)")]:
        row = [label]
        for t in TAGS:
            d = int48.get(t, {}).get(key)
            row.append(fmt_int(d) if d else "—")
        lines.append("| " + " | ".join(row) + " |")

    # 对比分析结论（自动计算关键差值）
    analysis = ["\n## 三、对比分析结论（核心看外部尺子有没有同步提升）"]
    if "base" in ext:
        b_pcb = ext["base"]["summary"].get("PCB-Bench SCQ (ICLR2026)", {}).get("acc")
        for t in ("mix_v1", "mix_v2", "mix_v3"):
            if t in ext and b_pcb is not None:
                t_pcb = ext[t]["summary"].get("PCB-Bench SCQ (ICLR2026)", {}).get("acc")
                diff = round((t_pcb - b_pcb) * 100, 2)
                int_diff_str = ""
                if t in int48 and int48[t].get("all") and int48.get("base", {}).get("all"):
                    d_int = round((int48[t]["all"]["exactRate"] - int48["base"]["all"]["exactRate"]) * 100, 2)
                    int_diff_str = f"，同期自出 48 题相对底座变化 {d_int:+.2f} 个百分点"
                analysis.append(f"- **{LABELS[t]} vs 底座**：外部 **PCB-Bench（PCB布局布线专业题）** 变化 **{diff:+.2f} 个百分点**{int_diff_str}。")
    if int48.get("base", {}).get("all") and int48.get("mix_v2"):
        b_all = int48["base"]["all"]["exactRate"]
        b_pcb_base = ext.get("base", {}).get("summary", {}).get("PCB-Bench SCQ (ICLR2026)", {}).get("acc")
        b_pcb_v2 = ext.get("mix_v2", {}).get("summary", {}).get("PCB-Bench SCQ (ICLR2026)", {}).get("acc")
        if b_pcb_base is not None and b_pcb_v2 is not None:
            analysis.append(f"- **自出题 vs 外部题的刻度差**：底座在自出 48 题上仅 {round(b_all*100,2)}%，但在外部 PCB-Bench SCQ 上达 **{round(b_pcb_base*100,2)}%**——证实自出题主要考的是私有 schema 与阈值规则的记忆对齐，而非模型原本不懂 PCB。")
            if b_pcb_v2 < b_pcb_base:
                analysis.append(f"- ⚠️ **遗忘警示**：mix_v2 在外部 PCB-Bench 上从 {round(b_pcb_base*100,2)}% 变为 {round(b_pcb_v2*100,2)}%，说明当前高比例私有 JSON/规则数据微调对通用 PCB 工程判断有一定挤压；后续配方应继续压缩私有规则背诵、加大真实工具轨迹与通用指令多样性。")
            else:
                analysis.append(f"- ✅ **正向结论**：mix_v2 在外部 PCB-Bench 上未退化（{round(b_pcb_base*100,2)}% → {round(b_pcb_v2*100,2)}%），说明微调在学会项目 schema 的同时守住了外部通用 PCB 知识。")

    lines += analysis
    out_md = ROOT / "reports/JOINT_BENCHMARK_REPORT.md"
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out_json = {
        "generatedAt": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
        "externalSummaries": {t: ext[t]["summary"] for t in ext},
        "internal48Summaries": int48,
    }
    (ROOT / "reports/joint_benchmark_summary.json").write_text(json.dumps(out_json, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[merge_joint] wrote {out_md}", flush=True)


if __name__ == "__main__":
    main()
