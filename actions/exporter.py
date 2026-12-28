"""把 EDA 返回的 File 数据落盘，避免弹保存对话框。"""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from . import executor


def _save(result: dict[str, Any], output_path: str) -> dict[str, Any]:
    if not result.get("ok"):
        return result
    value = result.get("value") or {}
    raw = value.get("base64")
    if not raw:
        return {"ok": False, "error": {"code": "NO_FILE_DATA", "message": "导出结果不含文件数据"}}
    data = base64.b64decode(raw)
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    return {
        "ok": True,
        "path": str(out),
        "bytes": len(data),
        "sourceFileName": value.get("fileName"),
        "mime": value.get("mime"),
    }


def export_gerber(session_id: str, output_path: str, fileName: str | None = None) -> dict[str, Any]:
    args = {"fileName": fileName} if fileName else {}
    result = executor.execute_action("export_gerber", args, session_id)
    return _save(result, output_path)


def export_bom(
    session_id: str,
    output_path: str,
    fileName: str | None = None,
    fileType: str = "csv",
) -> dict[str, Any]:
    result = executor.execute_action(
        "export_bom", {"fileName": fileName, "fileType": fileType}, session_id
    )
    return _save(result, output_path)


def export_step(
    session_id: str,
    output_path: str,
    fileName: str | None = None,
    fileType: str = "step",
) -> dict[str, Any]:
    result = executor.execute_action(
        "export_step", {"fileName": fileName, "fileType": fileType}, session_id
    )
    return _save(result, output_path)
