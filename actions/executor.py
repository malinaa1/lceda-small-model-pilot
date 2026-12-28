"""嘉立创EDA专业版动作执行器。

第一版只实现工程/会话/查询等已验证动作，其余动作在后续 M1 迭代中补齐。
所有写操作必须通过本模块执行，禁止直接拼命令，保证返回结构统一。
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent
TOOLS_FILE = ROOT / "tools.json"

EXE_CANDIDATES = [
    r"D:\Downlode\嘉立创EDA\lceda-pro\lceda-pro.exe",
    r"C:\Program Files\lceda-pro\lceda-pro.exe",
    r"C:\Program Files (x86)\lceda-pro\lceda-pro.exe",
]


def _exe() -> str:
    env = os.getenv("LCEDA_PRO_EXE")
    if env and Path(env).exists():
        return env
    for cand in EXE_CANDIDATES:
        if Path(cand).exists():
            return cand
    raise FileNotFoundError("未找到 lceda-pro.exe，请设置 LCEDA_PRO_EXE")


def cli(args: list[str], timeout_ms: int = 60000) -> dict[str, Any]:
    """运行 lceda-pro 命令并解析统一 JSON 返回。"""
    cmd = [_exe(), *args]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_ms / 1000,
    )
    stdout = proc.stdout.strip()
    try:
        data = json.loads(stdout)
    except Exception:
        data = {
            "ok": False,
            "error": {"code": "PARSE_ERROR", "message": stdout[:500] or proc.stderr[:500]},
        }
    if not data.get("ok"):
        data.setdefault("error", {"code": "CLI_ERROR", "message": proc.stderr[:500]})
    return data


def doctor() -> dict[str, Any]:
    return cli(["doctor"])


def list_sessions() -> dict[str, Any]:
    return cli(["session", "list"])


def open_headless(path: str | None = None) -> dict[str, Any]:
    args = ["open", "--headless", "true"]
    if path:
        args += ["--path", path]
    return cli(args)


def close_session(session_id: str, destroy: bool = True) -> dict[str, Any]:
    args = ["session", "close", "--session", session_id]
    if destroy:
        args += ["--destroy"]
    return cli(args)


def invoke(session_id: str, code: str, args: dict | None = None, timeout_ms: int = 120000) -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="lceda_action_") as tmp:
        code_file = Path(tmp) / "action.js"
        code_file.write_text(code, encoding="utf-8")
        cmd = ["invoke", "--session", session_id, "--code-file", str(code_file)]
        if args:
            cmd += ["--args", json.dumps(args, ensure_ascii=False)]
        cmd += ["--timeout", str(timeout_ms)]
        return cli(cmd, timeout_ms=timeout_ms + 5000)


def _js(name: str) -> str:
    path = ROOT / "scripts" / f"{name}.js"
    if not path.exists():
        raise NotImplementedError(f"动作脚本尚未实现：{name}")
    return path.read_text(encoding="utf-8")


def execute_action(action: str, arguments: dict, session_id: str | None = None) -> dict[str, Any]:
    """执行一个高层动作。会话相关动作不需要 session_id。"""
    if action == "list_sessions":
        return list_sessions()
    if action == "close_session":
        return close_session(arguments["session_id"], arguments.get("destroy", True))

    if session_id is None:
        return {"ok": False, "error": {"code": "NO_SESSION", "message": "该动作需要 session_id"}}

    if action == "new_project":
        workspace_file = ROOT / "workspace.json"
        if workspace_file.exists():
            workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
            arguments = {**arguments, "team_uuid": workspace["team_uuid"], "folder_uuid": workspace["folder_uuid"]}

    if action in {"open_schematic", "open_pcb"}:
        workspace_file = ROOT / "workspace.json"
        if workspace_file.exists():
            workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
            key = "schematic_page_uuid" if action == "open_schematic" else "pcb_uuid"
            arguments = {**arguments, "document_uuid": workspace[key]}

    # PCB 查询与检查动作：统一确保当前激活的是 PCB 文档。
    pcb_query_actions = {
        "get_pcb_components",
        "get_pcb_tracks",
        "get_pcb_vias",
        "get_pcb_polylines",
        "get_pcb_netlist",
        "run_drc",
        "get_drc_result",
    }
    pcb_write_actions = {
        "set_board_outline",
        "place_footprint",
        "move_component",
        "add_via",
        "route_net",
        "route_path",
        "import_netlist",
        "delete_primitives",
        "export_gerber",
        "export_bom",
        "export_step",
    }
    if action in pcb_query_actions or action in pcb_write_actions:
        open_result = execute_action("open_pcb", {}, session_id)
        if not open_result.get("ok"):
            return open_result
        if action == "import_netlist":
            workspace_file = ROOT / "workspace.json"
            if workspace_file.exists():
                workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
                arguments = {**arguments, "schematic_uuid": workspace["schematic_uuid"]}

    sch_actions = {
        "place_symbol",
        "add_wire",
        "add_net_label",
        "add_power_port",
        "get_schematic_components",
        "get_schematic_component_pins",
        "get_schematic_wires",
        "read_schematic_netlist",
        "delete_schematic_primitives",
    }
    if action in sch_actions:
        open_result = execute_action("open_schematic", {}, session_id)
        if not open_result.get("ok"):
            return open_result
        if action in {
            "add_net_label",
            "get_schematic_component_pins",
            "delete_schematic_primitives",
        }:
            workspace_file = ROOT / "workspace.json"
            if workspace_file.exists():
                workspace = json.loads(workspace_file.read_text(encoding="utf-8"))
                arguments = {
                    **arguments,
                    "project_uuid": workspace["project_uuid"],
                    "schematic_name": workspace["schematic_name"],
                    "schematic_page_name": workspace["schematic_page_name"],
                }

    code = _js(action)
    return invoke(session_id, code, arguments)


def load_tools() -> list[dict]:
    return json.loads(TOOLS_FILE.read_text(encoding="utf-8"))

