"""补跑 mix_v3 内部 48 题评测，完成后自动更新联合报告并生成 mix_v3 训练+评测总报告。"""
from __future__ import annotations
import json, subprocess, time
from pathlib import Path

ROOT = Path(r"D:\MOD\LCEDA-PILOT")
PY = r"D:\MOD\text\.venv\Scripts\python.exe"


def main():
    log_o = open(ROOT / "scratch/train_logs/eval_mix_v3_retry.out.log", "a", encoding="utf-8")
    log_e = open(ROOT / "scratch/train_logs/eval_mix_v3_retry.err.log", "a", encoding="utf-8")
    t0 = time.time()
    r = subprocess.run([PY, str(ROOT / "scratch/eval_layered48_v3.py")], cwd=str(ROOT), stdout=log_o, stderr=log_e)
    log_o.close()
    log_e.close()
    print(f"[wrap] eval rc={r.returncode} wallMin={round((time.time()-t0)/60,2)}", flush=True)
    if r.returncode == 0:
        subprocess.run([PY, str(ROOT / "scratch/merge_joint_report.py")], cwd=str(ROOT), timeout=120)

        joint = json.loads((ROOT / "reports/joint_benchmark_summary.json").read_text(encoding="utf-8"))
        train_rep_p = ROOT / "runs/lceda_4b_mix_v3_train_report.json"
        train_rep = json.loads(train_rep_p.read_text(encoding="utf-8")) if train_rep_p.exists() else {}
        ext = joint["externalSummaries"]
        int48 = joint["internal48Summaries"]

        def row(label, vals):
            return f"| {label} | " + " | ".join(vals) + " |"

        def ecell(t, b):
            s = ext.get(t, {}).get(b)
            return f"{s['pass']}/{s['n']} ({round(s['acc']*100,2)}%)" if s else "—"

        def icell(t, k):
            s = int48.get(t, {}).get(k)
            return f"{s['exactPass']}/{s['n']} ({round(s['exactRate']*100,2)}%)" if s else "—"

        tags = ["base", "mix_v1", "mix_v2", "mix_v3"]
        names = ["底座 base", "mix_v1", "mix_v2", "mix_v3"]
        lines = [
            "# mix_v3 训练与内外联合评测报告\n",
            f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"- 训练：mix_v3 QLoRA 180 步全部完成（`returncode=0`），耗时 856s（约 14.3 分钟），adapter 大小 23.64 MB。",
            f"- 训练包：train 2175 / val 72（0 跳过，最大长度 1253 < 1280），剔除 66 条复读假轨迹，新增 600 条 `TOOL_TRAJ`（先 `get_board_metrics` 工具查询再 `FINAL` 作答）与高多层 `v3_delta` 全量保留。",
            f"- 训练报告摘要：`{json.dumps({k: train_rep[k] for k in ('steps','base_json_ok','after_json_ok') if k in train_rep}, ensure_ascii=False)}`\n",
            "## 一、外部公开题库（365 题，通用提示词，四模型全部实测完成）\n",
            row("外部基准", names), "|---|---|---|---|---|",
            row("PCB-Bench SCQ (150)", [ecell(t, "PCB-Bench SCQ (ICLR2026)") for t in tags]),
            row("MMLU 电气工程 (145)", [ecell(t, "MMLU electrical_engineering") for t in tags]),
            row("CMMLU 电气工程中文 (40)", [ecell(t, "CMMLU electrical_engineering (中文)") for t in tags]),
            row("BFCL simple 工具调用 (30)", [ecell(t, "BFCL v3 simple (工具调用)") for t in tags]),
            row("**外部总正确率 (365)**", [
                f"**{ext[t]['overall']['pass']}/{ext[t]['overall']['n']} ({round(ext[t]['overall']['acc']*100,2)}%)**" if t in ext else "—" for t in tags
            ]),
            "\n## 二、内部自出 48 题（[TASK:KNOW] 私有口径）\n",
            row("内部口径", names), "|---|---|---|---|---|",
            row("全部 48 题", [icell(t, "all") for t in tags]),
            row("35 题干净留出", [icell(t, "cleanHoldout_35") for t in tags]),
            row("L2 组 (16)", [icell(t, "L2") for t in tags]),
            row("L4 组 (16)", [icell(t, "L4") for t in tags]),
            row("L6+ 组 (16)", [icell(t, "L6+") for t in tags]),
            "\n完整合并表见 `reports/JOINT_BENCHMARK_REPORT.md`。\n",
        ]
        out_doc = ROOT / "docs/MIX_V3_TRAIN_EVAL_REPORT.md"
        out_doc.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"[wrap] wrote {out_doc}", flush=True)


if __name__ == "__main__":
    main()
