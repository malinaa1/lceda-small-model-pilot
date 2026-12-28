# M0 环境检查记录

日期：2026-12-27

## 已确认

- 嘉立创EDA专业版已安装，目录：`D:\Downlode\嘉立创EDA\lceda-pro`。
- 当前安装版本：`2.2.40.3`。
- 数据目录：`C:\Users\tandu\Documents\LCEDA-Pro`。
- 项目目录已创建专用测试文件夹：`C:\Users\tandu\Documents\LCEDA-Pro\projects\lceda-agent-test`，不与用户旧文件混用。

## 阻塞项

- 官方 CLI / MCP 能力要求客户端版本 `V4.1.70` 及以上，当前版本 `2.2.40.3` 过旧。
- `lceda-pro doctor` 在当前版本上不可用，执行时会启动 GUI 并报网络/缓存错误，无法返回 CLI JSON。
- 结论：必须先升级嘉立创EDA专业版到最新版（当前官方为 `4.1.140`）才能继续 M1。

## 下一步

1. 用户在嘉立创官网下载并安装最新 Windows x64 客户端：`https://lceda.cn/page/download`。
2. 安装后重新执行：`lceda-pro doctor`。
3. 通过后进入 M1：搭建 25~35 个高层动作与执行校验脚本。

