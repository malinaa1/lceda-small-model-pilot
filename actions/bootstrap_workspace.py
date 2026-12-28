"""在嘉立创EDA云端工作区创建并记录专用测试文件夹。"""

from __future__ import annotations

import json
from pathlib import Path

import executor

ROOT = Path(__file__).resolve().parent
WORKSPACE_FILE = ROOT / "workspace.json"
TEST_FOLDER_NAME = "LCEDA-AI-TEST"


def main() -> None:
    if WORKSPACE_FILE.exists():
        data = json.loads(WORKSPACE_FILE.read_text(encoding="utf-8"))
        print("workspace already exists:", data.get("folder_name"))
        return

    sessions = executor.list_sessions()
    if not sessions.get("ok"):
        raise RuntimeError(f"list sessions failed: {sessions}")
    user_session = next(
        (s for s in sessions.get("value", []) if s.get("origin") == "user" and not s.get("headless")),
        None,
    )
    if user_session is None:
        raise RuntimeError("未找到已打开的嘉立创EDA用户会话，请先打开客户端并登录")
    session_id = user_session["sessionId"]
    owns_session = False
    try:
        teams = executor.invoke(session_id, "return await eda.dmt_Team.getAllTeamsInfo();")
        if not teams.get("ok") or not teams.get("value"):
            raise RuntimeError(f"get teams failed: {teams}")
        team_list = teams["value"]
        personal = next(
            (t for t in team_list if t.get("name") in {"个人", "Personal"}),
            team_list[0],
        )
        team_uuid = personal["uuid"]

        folders = executor.invoke(
            session_id,
            "const a=__CLI__.args; return await eda.dmt_Folder.getAllFoldersUuid(a.team_uuid);",
            {"team_uuid": team_uuid},
        )
        if not folders.get("ok"):
            raise RuntimeError(f"list folders failed: {folders}")

        existing_uuid = None
        for folder_uuid in folders.get("value", []):
            info = executor.invoke(
                session_id,
                "const a=__CLI__.args; return await eda.dmt_Folder.getFolderInfo(a.team_uuid, a.folder_uuid);",
                {"team_uuid": team_uuid, "folder_uuid": folder_uuid},
            )
            if info.get("ok") and info.get("value", {}).get("name") == TEST_FOLDER_NAME:
                existing_uuid = folder_uuid
                break

        if existing_uuid:
            folder_uuid = existing_uuid
        else:
            created = executor.invoke(
                session_id,
                "const a=__CLI__.args; return await eda.dmt_Folder.createFolder(a.name, a.team_uuid, undefined, a.description);",
                {"name": TEST_FOLDER_NAME, "team_uuid": team_uuid, "description": "LCEDA 小模型训练测试专用"},
            )
            if not created.get("ok") or not created.get("value"):
                raise RuntimeError(f"create folder failed: {created}")
            folder_uuid = created["value"]

        WORKSPACE_FILE.write_text(
            json.dumps(
                {
                    "team_uuid": team_uuid,
                    "folder_uuid": folder_uuid,
                    "folder_name": TEST_FOLDER_NAME,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        print("workspace ready:", TEST_FOLDER_NAME)
    finally:
        if owns_session:
            executor.close_session(session_id, True)


if __name__ == "__main__":
    main()

