# 到期拾物转售开发进度

范围：后端、迁移、接口文档、测试、本地运行入口，以及原 Vue 前端中的交易 Demo。真实模型权重下载和云端发布待后续完成。

- [x] 创建独立开发副本，保留原始调研仓库。
- [x] 安装轻量后端环境并验证原功能基线。
- [x] 新增公示期限、来源商品、订单、归属异议及迁移。
- [x] 实现自动草稿、管理员审核、订单和异议接口。
- [x] 联动原认领、交接、匹配、图片维护及记录清理。
- [x] 完成回归、迁移及并发验证，输出实际结果。
- [x] 交付启动方式、OpenAPI、对接文档和演示流程。

初始规则：新发布拾物认领期默认 90 天，可配置；历史记录不自动补认领截止时间。到期只生成待审草稿。上架要求管理员确认保管情况、处置依据、卖家及价格。身份凭证类不进入普通转售。

## 已完成的实现

- 新增 `app/models/trade.py`、`app/schemas/trade.py`、`app/routers/trade.py`。
- `circulation_service.py` 负责资格校验、草稿、审核、订单、异议及归还；`circulation_guard.py` 统一来源锁和认领通道判断。
- 自动扫描按来源唯一约束保持幂等，故障隔离到单条记录；已有认领阻止上架，未上架草稿允许正常归还。
- 原认领、交接码、自取、撤销、站内信成功入口、异步识别均接入交易状态约束。
- 商品图、来源快照图及关联历史纳入维护保护；历史数据升级不自动开启公示或转售。
- `0011_circulation` 迁移、前端 OpenAPI、轻量依赖、启动器、演示脚本、Docker 部署文件和复用许可说明已交付。

## 2026-12-07 验证记录

环境：Python 3.12.8；虚拟环境、缓存、上传件、SQLite 数据、测试临时文件均在 E 盘。真实数据库使用 MySQL 8.4.7 便携版，位于 `E:\CodexWork\tools\mysql`，未安装 Windows 服务。

| 验证 | 实际结果 |
|---|---|
| 改动前 auth / flow_v2 / handover 基线 | 43 passed |
| 全量 pytest 回归 | 508 passed，7 skipped，26 warnings，251.44 秒 |
| 最后新增边界及交易/MySQL 定向回归 | 31 passed，13 warnings，22.90 秒 |
| 最终异步识别、原认领流程和迁移回归 | 43 passed，5 warnings，35.39 秒 |
| 真实 HTTP 冒烟 | 自动扫描草稿 → 管理员编辑审核 → 买家下单 → 确认成交；source=1、product=1、order=1，关联正确 |
| 健康与 Swagger | `/health` 与 `/docs` 均 HTTP 200 |
| 新增代码 Ruff | 通过 |
| `git diff --check` | 通过 |
| Docker Compose 静态配置检查 | `docker compose -f compose.backend.yml config --quiet` 通过；未构建镜像 |

全量套件的 7 个 skip 包括：3 个新增 MySQL 测试未设置专用环境变量、原 3306 MySQL 测试没有服务、3 个真实模型/图片条件不具备。随后在 3307 临时 MySQL 实例上单独执行并通过全部 4 个 MySQL 用例（含后来增加的旧快照回归），没有把 skip 当作并发验证成功。

MySQL 使用 InnoDB / REPEATABLE READ，验证真实迁移升级与回退、两名买家只产生一个有效订单、认领与上架不能同时成功、两个扫描器只生成一个草稿，以及异步处理在旧事务快照下仍读取最新交易状态。每个测试新建随机数据库，结束删除自身测试库。

验证结束后已通过 mysqladmin 正常关闭 3307 临时实例；安装包及便携程序留在 E 盘供复现。本地后端仍使用开发用 SQLite。

SQLite 另验证真实旧结构迁移后历史记录的公示日期保持 NULL。新增异议冲突、草稿归还及 MySQL 快照边界是在全量回归后加入，并通过上述 31 项定向回归。

## 交接入口

- `README.backend.md`：简短入口。
- `docs/backend-integration.md`：前端接口清单、请求示例、状态规则、启动部署和演示顺序。
- `docs/openapi.json`：前端可直接导入的完整接口定义。
- `.local/trade-demo-accounts.json`：本机随机演示账号；不进入 Git。

交付时本地后端运行于 `http://127.0.0.1:8000`，进程 PID 14964，已加载最终代码。日志位于 `.local/backend.stdout.log` 与 `.local/backend.stderr.log`。本次后台启动的进程可用 PowerShell `Stop-Process -Id 14964` 停止；后续重新启动时 PID 会变化。

## 后续团队工作

前端已接入草稿审核、市场、订单、拾物流转记录和归属异议 Demo；后续可完善图片替换、期限管理、交易联系信息和更细致的交互。真实 YOLO / YOLO-World / CLIP 推理依赖、权重及识别效果没有在本次环境中验证；当前识别降级可用，不影响人工处理与转售闭环。

Docker 引擎未运行，因此提供了部署文件但未执行镜像构建与云端发布。正式环境的公示期限、保管责任、卖家身份、处置依据由团队/学校明确后配置。

## 2026-12-08 前端 Demo

- 在 `web` 原工程新增二手市场、我的交易、转售管理三页，复用原登录、导航、Element Plus 和青绿色样式。
- 管理员可扫描到期拾物、编辑草稿、选择交付负责人、审核上架、拒绝/下架并处理归属异议。
- 普通用户可搜索、查看来源、预约购买、取消、确认收货及提出异议；拾得者可查看到期后的记录。
- `scripts/seed_trade_showcase.py` 提供两件在售、一件待审和一件公示中虚构物品，配示意插图。重复执行不重置已有记录。
- 类型检查、生产构建通过，现有前端 Vitest 8 项通过。
- 经 Vite 5175 代理完成实际 HTTP 联调：登录、签名图片、搜索、保存无价格草稿、管理员筛选和账号列表、权限隔离、预约/取消、流转历史及异议列表。
- 测试预约已取消，商品 #2 恢复在售，商品 #4 保持待审。没有消耗用户体验所需的演示样例。
- 浏览器访问宿主不可用，原生 Edge 窗口控制也未成功，因此尚未完成浏览器点击与视觉验收；构建和 HTTP 联调不替代这项检查。
- 启动与体验步骤见 [frontend-demo.md](frontend-demo.md)。

## 2026-12-09 交接准备：本地基线、启动脚本与浏览器验收

**本地基线**：目录名与文档对齐（`E:\CodexWork\campus-lost-found-trade`）；建立 git 仓库并提交 437 个文件，打标签 `baseline-2026-12-09`；生成全仓 bundle 备份（`git bundle verify` 通过），双盘各一份。原 `.gitattributes` 追加 `*.bat` / `*.cmd` 的 CRLF 规则——LF 会让批处理里的 `start` 与括号块解析失败。

**启动脚本**：`start_site.bat` 原先直接起 uvicorn，不生成 `.env`、不跑迁移、监听 `0.0.0.0`。重写后依次执行"生成配置与迁移 → 起后端 → 起前端"，只监听 `127.0.0.1`，输出全 ASCII（`chcp 65001` 与中文 `echo` 混用会拆行）。

**演示数据**：`scripts/seed_trade_showcase.py` 报"请补全标题、描述、图片、价格、卖家和处置依据"。原因是会话配置 `autoflush=False`，而 `approve()` 内部以 `populate_existing` 重读商品行，覆盖了内存中刚填的价格与卖家。补 `db.flush()` 后正常生成 5 件拾物 / 3 件商品。

**浏览器验收**：装 Playwright（复用系统 Edge，不下载浏览器），首轮起连续失败，逐层定位到四个根因，且都不是被测代码的问题：

1. `circulation_worker` 在服务启动 1 秒后扫描到期拾物并自动创建「待审核：{分类}」草稿（`circulation_service.py:80`），共享库时"待审核"列表在跑测途中变化，断言必然漂移。
2. 登录限流 5 次/分钟，用例需登录 6~7 次，必然 429。
3. 人工在浏览器里操作同一演示站点，与自动化抢同一件商品。
4. 断言未考虑 Element Plus 的过渡：消息存活 3 秒导致同类元素命中多个；对话框淡出期间遮罩拦截点击；DOM 断言通过时页面仍在过渡，截图拍成半透明。

解决方式是让验收跑在独立的一整套栈上（`dev.e2e.db` + 后端 8001 + 前端 5176，关闭到期扫描、维护任务与限流），为此把前端端口与代理目标改为可由 `VITE_PORT` / `VITE_PROXY_TARGET` 覆盖，不设变量时行为不变。用例改为"商品名不写死 + 管理员自行扫描"，不再依赖 seed 的预置状态。

最终结果：2 条用例通过（约 50 秒），13 张截图；重置并连续复跑三轮均通过。工程与脚本已入库到 `e2e/`，接管步骤见 [team-handoff.md](team-handoff.md) 第 6.2 节。

**同时发现的界面缺陷（未修改，已记入待办）**：

- 「全部商品」筛选项的 `value` 为空字符串，el-select 回退到 placeholder，且项目未配置 Element Plus 中文 locale，筛选框显示英文 `Select`。
- 扫描生成的草稿标题固定为「待审核：{分类}」、描述写「图片为演示占位图」，管理员若不改标题和图片就直接上架，市场里会出现内部命名配纯色占位图。

## 2026-12-09 门禁闭环：漏洞清理、EXIF 静默回归与筛选框修复

**背景**：上一轮只跑过 pytest，ruff / pip-audit / 评测三项从未在本地执行；筛选框英文占位符仍是用户可见缺陷。本轮把它们做完，并把"怎么跑门禁"固化成一条命令。

**门禁固化**：新增 `gate.bat`（入口，用进程级 `-ExecutionPolicy Bypass` 绕过 Windows 默认 Restricted）与 `scripts/gate.ps1`（本体，UTF-8 BOM + CRLF + ASCII 输出）。串起前端 type-check / 单测 / 构建与后端 ruff / pip-audit / 评测 / pytest，退出码 0-1 可挂 pre-push。另新增 `requirements-dev.txt` 钉住 `ruff==0.17.6`、`pip_audit==2.10.1`（CI 里这两件不锁版本）。

**pip-audit 从 42 个漏洞到 0**：全部集中在 Pillow 12.3.0，修复版本 13.0.0。而两处约束写的是 `Pillow>=12.2,<13.0`——上界恰好把修复版本挡在外面。放宽为 `>=13.0,<14.0` 并更新两个 lock 的 pin 后扫描归零。

**升级带出一个静默回归**：Pillow 13 移除了私有 `Image._getexif`。`app/utils/exif.py` 原本是 `getattr(img, "_getexif", lambda: None)()`，有默认值兜底，因此升级后不报错、不抛异常，只是 EXIF 时间与 GPS 全部变成 `None`，测试也全绿（该路径没有任何测试）。改用公开 `getexif()`；GPS 子 IFD 改走 `get_ifd(0x8825)`；`_to_degrees` 兼容 `IFDRational`（旧接口返回 `(分子,分母)` 元组，新接口返回有理数对象）。新增 `tests/test_exif.py` 4 条用例（正常提取、南纬西经取负、无 EXIF、非法字节兜底），顺带补上这条路径长期缺失的测试覆盖。

**筛选框修复**：`TradeAdminView.vue` 的 `<el-option label="全部商品" value="" />` 改为哨兵值 `'all'`，查询层再转回空串；`App.vue` 加 `ElConfigProvider :locale="zhCn"`，分页器与日期控件一并中文化（`ElMessageBox` 属 JS 调用不读该 locale，但各调用点已显式传中文字案）。`e2e/specs/trade-flow.spec.ts` 增加回归守卫：选中"全部商品"后筛选框必须显示「全部商品」。

**最终门禁结果**：ruff 全绿；pip-audit 0 漏洞；评测主集 F1 78.0%（阈值 76）；pytest 514 passed / 8 skipped；前端 type-check 0 错误、单测 8 passed、构建 1.7s。
