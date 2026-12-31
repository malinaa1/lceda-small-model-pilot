# 标准版 150 条迁移流水线（v4 数据扩容第 4 条路）

日期：2026-12-31 · 目标：把 `pending_v4_types.json` 里 150 个**标准版**开源工程迁到专业版账号，走 headless 剖解进数据集。

## 1. 总览

| 阶段 | 动作 | 结果 |
|---|---|---|
| 0 跳过 | 上午已人工跑过的 4 个测试工程（RT300、大功率 ZVS、ESP32-MPPT、AT32_POWER） | —（已入库/已隔离） |
| 1 克隆 | 开源广场同源页 `POST /api/project/<uuid>/fork`，body `{}` | **141 / 146 成功**，5 条返回 `code:104019 工程克隆失败`（M128数控电源G01、六路249W桌面充电器、屏显100W快充充电宝、ODrive AP1.0-DRV8303版、t12-858d烙铁热风枪通用焊台二合一） |
| 2 迁移 | 专业版网页 `pro.lceda.cn/editor` 开始页「迁移标准版」→ 勾选工程 → 确认 → 「导入文档」归属个人 → 导入 | **140 / 141 成功**；1 条 `2022电子设计竞赛省赛F题跟随小车设计 copy` 点确认无任何网络请求/无反应，标 `std_blocked` 待重试 |
| 3 剖解 | `scratch/batch_std_pro_dissect.py` headless `openProject(pro_uuid)` + `pcb_stats_v4b.js` | **132 / 140 成功**（含 4 条仅原理图：2 层 108、4 层 20）；**8 条失败**（全部 `no_pcb_no_net`，错误 `SyntaxError: Unexpected end of JSON input`，复跑一次仍失败）→ `quarantine_std_v4.jsonl`；已并入主表 `fingerprints_v4.jsonl`（373 → **505**）并重算 `reports/v4_dataset_report.md` |

状态总表：`data/oshwhub/std_pipeline.json`，每条记录 `name / clone_uuid / clone_title / pro_uuid / pro_name / migrated_at`（或 `fork_err` / `std_blocked`）。
迁移产物的工程名规律：`<克隆标题>_<YYYY-MM-DD_HH-MM-SS>`，如 `TYPEC输入可调电源 copy_2026-12-31_12-25-56`。

## 2. 关键接口（浏览器同源 fetch 验证可用）

- 克隆：`POST https://oshwhub.com/api/project/<uuid>/fork` → `{success:true, result:{uuid, title, path}}`（title = 原名 + ` copy`）。
- 标准版工程列表（迁移对话框同款）：`GET https://pro.lceda.cn/api/std/projects?document=true&page=1&pageSize=50&search=<词>`。
- 专业版工程列表（核对迁移产物）：`GET https://pro.lceda.cn/api/projects?page=1&pageSize=20&search=<词>`。
- 迁移本体不是单个接口：点「导入」后依次能看到 `GET /api/std/documents/<doc>` ×N → `POST /api/v5/projects/add` → `POST /api/v4/projects/<new>/branches` → `.../histories` → `.../structures`，新 uuid 即此时产生。所以批量走 UI 自动化，不手搓导入协议。

## 3. 浏览器自动化要点（踩坑记录，省得重踩）

1. **React 重渲染会换掉 DOM 节点**：`let root = okBtn; … root.querySelectorAll('tr')` 这种缓存引用在点击/切换标签后变 stale，现象是「点了标签但读到的还是上一份列表」。必须每一步现查 `document`。
2. **对话框会记住上次的标签**：上一次看的是「元件(1647542 条)」时，下次打开默认还是元件表，搜工程名永远搜不到。打开后先确认首行含 `tangfljw`（工程表的「工程归属」列），否则点 `工程(N)` 标签再验证，最多重试 4 次。
3. **搜索框是受控输入**：`inp.value = title` 不够，要用 `Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set` + `inp.dispatchEvent(new Event('input',{bubbles:true}))`，等 ~0.9s 再找行。
4. **确认 → 导入文档 弹窗异步延迟 0.5–1.5s**：`确认` 后轮询可见「导入」按钮（最多 10s），出现后等 ~0.9s 再点；点击后以「导入按钮消失」为完成判据（不要用 `document.body.innerText.includes('导入文档')`，会被隐藏节点干扰）。
5. **单个工具调用时长限制**：BUA `evaluate` 的长等待会 DEADLINE（超时后脚本被掐断、弹窗可能留在半路，下一轮会「确认」无响应的假象）。做法：把 `migrateOne` 挂到 `window.__MIG`、跑批函数挂 `window.__RUN(budgetMs)`，每次调用给固定预算（30–38s）自然返回，逐条把结果 `POST 127.0.0.1:8765/std_save` 落盘，可断点续跑。
6. **辅助服务**：`scratch/std_helper.py`（127.0.0.1:8765，CORS 放开），`GET /std_pending`（未克隆）、`GET /std_todo`（已克隆未迁移且未 blocked）、`POST /std_save`（合并写 `std_pipeline.json`）。
7. 单块迁移耗时 ≈ 6–12 秒（搜行 ~1s + 选行/确认 ~1.5s + 导入 ~2–4s + 核对工程列表 ~1s）。

## 4. 剖解（Phase 3）

- 脚本：`scratch/batch_std_pro_dissect.py`（`import batch_v4_pro` 复用 `cli / dissect / new_session / warm`），读 `std_pipeline.json` 的 `pro_uuid`，写 `data/oshwhub/fingerprints_std_v4.jsonl`（记录带 `src_uuid / pro_name / via:"std_migrate"`），每 6 块或 360s 换一次 headless 会话，每块写 `reports/progress_std_pro.html`。
- 与 `batch_assets_v4.py` 并发跑时内存约剩 3–4.4G（16G 机），实测稳定；不要同时开第三个 EDA 会话。
- 已知现象：`无抽头ZVS感应加热 2管` 连续 2 次剖解返回 `no_pcb_no_net`（迁移后的工程可能只有原理图/PCB 未迁过来），先记为失败，待全量跑完统一复核是否是个例。

## 4b. 剖解最终结果（140 块）

- 成功 **132**（94.3%），失败 **8**（全为 `no_pcb_no_net`，`err: SyntaxError: Unexpected end of JSON input`，复跑一次仍同样失败；名单：无抽头ZVS感应加热 2管、支持PD3.1/米PPS与Emarker读取的USB电压电流表、RTL9210 NVME 2230 转接板、富斯6X航模遥控 电池仓改ELRS高频头、3旋钮13键自定义小键盘、5.8G双双菱天线、box-keychain、直流低压加热台 DC/Mini）→ `data/oshwhub/quarantine_std_v4.jsonl`。
- 成功里层数：2 层 108、4 层 20、仅原理图 4。
- 质量待复核（走线=0，属铺铜/简单板或迁移内容缺失，暂保留）：`WiFi天线 蹭网神器 PCB版本`（焊盘1/铺铜1）、`升级版M328电子负载G01`（焊盘8/铺铜2）、`加热台量产计划`（焊盘25/过孔66/铺铜4填2）。
- 合并：`fingerprints_v4.jsonl` 373 → **505**（备份 `fingerprints_v4.jsonl.bak_before_std_merge`）；重跑 `scratch/analyze_v4.py` 更新 `reports/v4_dataset_report.md`（A 136 / B 297 / C 56；有走线 489、仅原理图 6、空 PCB 10）。

## 5. 待办

- [x] 140 块剖解跑完（132 成功 / 8 隔离），并入主数据集。
- [ ] 新并入的 132 块需要补资产（铜层截图+网表实体）：当前 `batch_assets_v4.py` 只覆盖原 372 块，待其跑完后对新增 uuid 再跑一轮。
- [ ] `std_blocked` 的 1 条（2022电赛F题跟随小车）：重开会话后重试迁移。
- [ ] 5 条 fork `104019`：隔时间重试或放弃。
