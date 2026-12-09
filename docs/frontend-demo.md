# 原失物招领前端 + 到期转售 Demo

主工程：本仓库根目录，前端位于 `web`。本 Demo 调用真实后端和本地 SQLite，所有演示商品为虚构物品，图片为示意插图。

## 现在打开

- 页面：http://127.0.0.1:5175/#/market
- 后端接口文档：http://127.0.0.1:8000/docs
- 未登录会跳转登录页。账号和随机密码保存在本机 [trade-demo-accounts.json](../.local/trade-demo-accounts.json)，不要将该文件提交到 Git。

| 身份 | 登录学号 | 体验内容 |
|---|---|---|
| 买家 | `trade_demo_buyer` | 浏览、预约购买、取消或确认收到物品、提交归属异议 |
| 管理员 | `trade_demo_admin` | 草稿编辑、审核上架、下架、归属核验 |
| 拾得者/交付负责人 | `trade_demo_finder` | 拾物流转记录和需要交付的订单 |

登录使用上述学号及账号文件中对应的 `password`，不能任意填写。切换身份可退出登录，也可用两个浏览器窗口分别登录。

## 建议演示顺序

1. 买家进入「二手市场」，查看墨绿书包和深蓝耳机；打开详情查看价格及来源拾物编号。
2. 预约一件物品，进入「我的交易」查看订单。取消后物品恢复在售；确认收到物品后交易完成，商品不再出现在在售列表。
3. 管理员进入「转售管理」，默认显示待审雨伞。点击「编辑与审核」，填写售价及虚构演示处置依据，选择交付负责人，勾选两项核查，然后审核上架。
4. 买家刷新市场，即可看到审核后的雨伞。管理员还可切换「全部商品」检查来源记录。
5. 拾得者进入「我的交易 → 拾物流转记录」，查看仍在公示的保温杯、待审/在售/已售物品的不同阶段。
6. 可选：买家在商品详情点击「这是我的遗失物品」提交演示证据；管理员在「转售管理 → 归属异议」处理。未成交商品会冻结，驳回后恢复适用状态；认定归属成立后停止交易，等待归还交接。

页面操作会保存到数据库，刷新不会重置。现有脚本只补充缺失的演示记录，不会把已售商品或已审核草稿自动恢复。

原公示栏、发布、匹配、站内消息和交接页面仍可使用。交易专属聊天、在线支付、前端图片替换、公示期限调整尚未加入本次 Demo；线下交付需要自行安排。

## 重新启动

交付时前后端已在本机运行。若页面打不开，可分别在两个 PowerShell 终端启动；端口已占用时不要重复启动。

后端：

```powershell
# 在仓库根目录执行
$env:DEBUG = 'true'
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/run_backend.py --port 8000
```

前端：

```powershell
Set-Location web    # 从仓库根目录进入前端目录
npm.cmd run dev -- --host 127.0.0.1
```

已安装依赖，无需为当前演示重新安装。Vite 将 `/api` 和 `/uploads` 转发到 `127.0.0.1:8000`。前端端口固定为 5175。

首次在新的本地数据库准备样例时，先按后端说明初始化数据库，再执行：

```powershell
# 在仓库根目录执行
$env:DEBUG = 'true'
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/seed_trade_demo.py
.venv\Scripts\python.exe scripts/seed_trade_showcase.py
```

展示脚本只允许本地 SQLite。当前后台日志位于 `.local/frontend.stdout.log`、`.local/frontend.stderr.log` 和 `.local/backend.*.log`。

## 验证与边界

已通过 Vue TypeScript 类型检查、Vite 生产构建和现有 8 项前端测试。通过 5175 代理实际验证了登录、图片、搜索、无价格草稿保存、权限隔离、下单取消、流转记录和异议查询。

浏览器自动化验收已完成（Playwright 驱动系统已安装的 Edge，headless），脚本与截图位于 `e2e/`（**已入库**，队友 clone 后可直接跑）。真实模型权重和云服务器部署仍属于后续工作。

## 本地浏览器验收

验收用例会真实写库（预约/审核/异议），务必跑在**独立栈**上，避免与日常开发实例互相干扰：

| 用途 | 前端 | 后端 | 数据库 |
|---|---|---|---|
| 日常开发 | 5175 | 8000 | `dev.db` |
| 自动化验收 | 5176 | 8001 | `dev.e2e.db` |

```powershell
# 1) 准备独立演示库（alembic 迁移 + 两份 seed）
bash e2e/prepare-e2e-db.sh

# 2) 独立后端：关闭后台扫描与接口限流
#    到期扫描 worker 会在启动 1 秒后自动把拾物转成「待审核」草稿，让列表凭空变化；
#    用例要登录 7 次，而登录限流是 5 次/分钟，不关必然 429。
$env:DATABASE_URL = 'sqlite:///./dev.e2e.db'
$env:CIRCULATION_WORKER_ENABLED = 'false'
$env:MAINTENANCE_ENABLED = 'false'
$env:RECOGNITION_WORKER_ENABLED = 'false'
$env:RATE_LIMIT_ENABLED = 'false'
.venv\Scripts\python.exe scripts/run_backend.py --host 127.0.0.1 --port 8001

# 3) 独立前端（在 web 目录执行）
$env:VITE_PORT = '5176'
$env:VITE_PROXY_TARGET = 'http://127.0.0.1:8001'
npm.cmd run dev

# 4) 跑验收（在 e2e 目录执行）
$env:E2E_BASE_URL = 'http://127.0.0.1:5176'
npx --no-install playwright test --workers=1 --reporter=list
```

用例共三条，**必须按声明顺序跑**（`--workers=1`）：

1. `01 买家：市场列表与详情（只读）`
2. `02 管理员：到期待转售拾物与期限调整入口（只读）`
3. `03 主线：预约 → 取消 → 审核上架 → 流转 → 异议（单条串行）`

02 之所以排在 03 之前：03 的主线会「扫描到期拾物」并把它们转成待审草稿，跑完之后库里就没有仍处于认领期、可延长的行了，02 里的「延长认领期限」按钮会全部变成禁用态，用例会失败。

商品名不写死，运行时从在售列表/待审草稿动态选取；管理员段先点「扫描到期拾物」生成待审草稿，故不依赖 seed 预置的草稿状态。当前结果 **3 passed（约 1 分钟）**，截图落在 `e2e/shots/`。

`npx playwright test` 会联网检查版本（实测可卡数分钟），加 `--no-install` 直接用本地已装版本，启动降到数秒。
