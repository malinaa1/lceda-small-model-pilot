"""训练与评测用的闸门层。

原则：模型训练回滚与最终验收只认真实 EDA 的确定性结果，不认合成分数。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from . import executor, verifier


@dataclass
class GateConfig:
    required_checks: list[str] = field(
        default_factory=lambda: [
            "outline",
            "placement_inside_outline",
            "component_spacing",
            "drc",
        ]
    )
    allow_skip: bool = True
    # 允许的告警检查；这些检查出现 warn 不阻断。
    warn_ok_checks: set[str] = field(default_factory=lambda: {"dangling_tracks"})


@dataclass
class GateResult:
    passed: bool
    blocked_by: list[str] = field(default_factory=list)
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "blocked_by": self.blocked_by,
            "evidence": self.evidence,
        }


def evaluate_report(report: dict[str, Any], cfg: GateConfig | None = None) -> GateResult:
    cfg = cfg or GateConfig()
    findings = {f["check"]: f for f in report.get("findings", [])}
    blocked: list[str] = []
    evidence: dict[str, Any] = {}

    for check in cfg.required_checks:
        finding = findings.get(check)
        if finding is None:
            blocked.append(f"{check}:missing")
            evidence[check] = "missing"
            continue
        status = finding["status"]
        evidence[check] = {"status": status, "message": finding["message"]}
        if status == "fail":
            blocked.append(check)
        elif status == "warn":
            if check not in cfg.warn_ok_checks:
                blocked.append(check)
        elif status == "skip" and not cfg.allow_skip:
            blocked.append(check)

    evidence["summary"] = report.get("summary")
    evidence["snapshot_counts"] = report.get("snapshot_counts")
    return GateResult(passed=not blocked, blocked_by=blocked, evidence=evidence)


def run_and_gate(session_id: str, cfg: GateConfig | None = None) -> dict[str, Any]:
    report = verifier.verify_pcb(session_id)
    gate = evaluate_report(report, cfg)
    return {"ok": gate.passed, "gate": gate.as_dict(), "verifier_report": report}


def run_sequence(
    session_id: str,
    steps: list[dict[str, Any]],
    gate_cfg: GateConfig | None = None,
    allow_fail: bool = False,
) -> dict[str, Any]:
    """在真实 EDA 中回放动作序列并做最终闸门。

    steps: [{"action": str, "arguments": dict, "expect": dict(optional)}]
    每个步骤执行后记录 ok / value / error。若步骤失败且 allow_fail=False，立即终止。
    """
    trace: list[dict[str, Any]] = []
    aborted = False
    for i, step in enumerate(steps):
        result = executor.execute_action(step.get("action", ""), step.get("arguments", {}), session_id)
        entry = {
            "index": i,
            "action": step.get("action"),
            "arguments": step.get("arguments"),
            "ok": bool(result.get("ok")),
            "value": result.get("value"),
            "error": result.get("error"),
        }
        trace.append(entry)
        if not entry["ok"] and not allow_fail:
            aborted = True
            break

    gate_result = run_and_gate(session_id, gate_cfg) if not aborted else None
    passed = (not aborted) and bool(gate_result and gate_result["ok"])
    return {
        "ok": passed,
        "aborted": aborted,
        "steps": trace,
        "gate": gate_result.get("gate") if gate_result else None,
        "verifier_report": gate_result.get("verifier_report") if gate_result else None,
    }
