# 团队协作交接：当前进度、验收方式与待办

> 最后更新：2026-12-09　｜　适用对象：接手前端开发的同学
> 这是"项目现在到哪了"的唯一入口。**每次有实质改动，请在文末【变更记录】追加一行**，不要新建同类文档。

---

## 1. 一句话现状

前端页面已经能跑通完整交易主线（拾物 → 到期草稿 → 审核上架 → 预约 → 取消/成交 → 归属异议），并由浏览器自动化真实点击验收过；**三个前端入口（草稿换图、认领期限调整、订单页联系拾得者）已补齐，两个 UI 缺陷（筛选框英文、草稿标题外泄内部命名）已修**，代码已推送到 GitHub `main`。

**截至 2026-12-09 22:15，本地能做的活已经收口**：P0（推仓库、锁依赖、跑门禁）与 P1（用户可见缺口）全部完成，两把锁的核心版本已对齐，指向「已完成项」的过期文档已清干净，本地门禁 7/7 全绿（ruff / pip-audit 0 漏洞 / 评测 F1 78.0% / pytest 523 passed / 前端 type-check + 8 单测 + build）。

**剩下的三件大事都不在本地**：① 容器化从没构建过（唯一零门禁覆盖的环节），而且两个后端 `Dockerfile` 口径打架；② 真实 MySQL 路径与 Linux 环境未验证（本地库是 SQLite，`tests/db_tests` 自动 skip）；③ 模型识别全降级（`weights/` 为空、torch 未装），论文卖点在演示时不成立。**完整待办见 §7.1**，按风险排序、带验收标准。

---

## 2. 技术栈与实测版本

前端为 **Vue 3 + TypeScript（strict）+ Vite**，不用 `.js`，不允许 `any` / `@ts-ignore`。版本以 `web/node_modules` 实际安装为准：

| 类别 | 依赖 | 版本 |
|---|---|---|
| 框架 | vue | 3.5.40 |
| 语言 | typescript | 5.9.3 |
| 构建 | vite / @vitejs/plugin-vue | 8.3.1 / 6.0.9 |
| 路由 | vue-router（Hash 模式） | 4.6.4 |
| 状态 | pinia（setup store） | 2.3.1 |
| UI | element-plus（unplugin 按需） | 2.14.3 |
| 请求 | axios | 1.18.1 |
| 检查 | vue-tsc / vitest / jsdom | 2.2.12 / 5.0.1 / 25.0.1 |

后端：Python 3.12.4、FastAPI 0.166.0、SQLAlchemy 2.1.10、Pydantic 2.14.4、Alembic。本地库为 SQLite（`dev.db`），正式环境走 MySQL。

本机工具链：Node 22.22.2 / npm 10.9.7。

> **依赖分两条链，装哪个取决于你要不要跑视觉模型：**
> - **轻量（默认，前端联调 / 日常后端开发）** → 装 `requirements-backend.lock`，53 个包，不含 torch。
> - **全量（需要真实 YOLO / CLIP 识别）** → 装 `requirements.lock`，含 torch 2.14 / ultralytics / CLIP。
>
> 两个 `.txt` 都只是范围约束的**源文件，不要直接装**。改依赖后必须重新 `pip-compile` 生成对应 lock，命令写在文件头部注释里。
>
> ~~已知偏差：全量 `requirements.lock` 的核心包比轻量锁旧。~~ **2026-12-09 已消除**：全量锁以轻量锁为 `--constraint` 重新生成，后端 32 个包对齐到 0.166 系，ML 那一片（torch / torchvision / ultralytics / numpy）零变化。重生成方法与「本机 HTTPS 到 GitHub 不通、需临时重写到 SSH」的坑记在 §6.4。

---

## 3. 五分钟跑起来

### 3.0 先把代码拿到本地

仓库：`git@github.com:jsnjf/campus-lost-found-trade.git`（私有，走 SSH）。

**一次性准备**（每台机器只做一次；`~/.ssh` 下已有 `id_*.pub` 的跳过生成，直接复制已有的。生成时口令两次直接回车留空，否则每次用密钥都要输密码）：

```powershell
ssh-keygen -t ed25519 -C "你的名字@你的机器" -f $env:USERPROFILE\.ssh\id_ed25519_github_campus
Get-Content $env:USERPROFILE\.ssh\id_ed25519_github_campus.pub | Set-Clipboard
```

把剪贴板内容（`ssh-ed25519 AAAA...` 开头的一整行）贴到 GitHub → Settings → SSH and GPG keys → New SSH key，Title 随便写。然后验证：

```powershell
ssh -T git@github.com   # 期望：Hi <用户名>! You've successfully authenticated...
```

**克隆与日常同步**：

```powershell
git clone git@github.com:jsnjf/campus-lost-found-trade.git
cd campus-lost-found-trade
git config user.name  "你的名字"
git config user.email "你的邮箱"
git log --oneline -3      # 能列出提交即成功
```

- 目录名是 `campus-lost-found-trade`（**不带 `-main`**），本手册所有相对路径都以它为根。
- 唯一长期分支是 `main`，直接在上面开发；要开临时分支请自己收尾合回，别把半成品留在远端。
- 每次开工先 `git pull --rebase`，提交前再拉一次，避免无谓的合并提交。
- 不该进版本库的：`dev.db` / `*.db-wal` / `.local/` / `.env`。`.gitignore` 已覆盖，**不要 `git add -f` 绕过**（远端初始提交就误带过 4MB 的 `_mvp_qa_*.db-wal`，已清理）。

**拉不下来时按现象对号**：

| 现象 | 原因与处理 |
|---|---|
| `Permission denied (publickey)` | 公钥没加到 GitHub，或用了别的密钥。`ssh -vT git@github.com` 看有没有 offer `id_ed25519_github_campus` |
| 连接卡住后超时 | 网络封了 22 端口。在 `~/.ssh/config` 的 `Host github.com` 段改成 `HostName ssh.github.com` + `Port 443` |
| `Host key verification failed` | `ssh-keyscan github.com >> ~/.ssh/known_hosts` |
| `Repository not found` | 仓库是私有的，需要 owner 在 Settings → Collaborators 里邀请你的 GitHub 账号 |

> HTTPS 备选：`git clone https://github.com/jsnjf/campus-lost-found-trade.git`。但本机实测 HTTPS 到 github.com 不通（连接被重置）、只有 SSH 可用，走 HTTPS 前先确认自己的网络能打开仓库页面。

### 3.1 后端（仓库根目录）

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-backend.lock
$env:DEBUG = 'true'; $env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/run_backend.py --prepare-only   # 生成 .env + 随机 JWT 密钥 + 迁移
.venv\Scripts\python.exe scripts/seed_trade_demo.py              # 演示账号 → .local/trade-demo-accounts.json
.venv\Scripts\python.exe scripts/seed_trade_showcase.py           # 演示商品 2 在售 / 1 待审 / 1 公示中
.venv\Scripts\python.exe scripts/run_backend.py --port 8000
```

或直接双击仓库根的 `start_site.bat`，它会依次做上面全部步骤并起前后端两个窗口（只监听 127.0.0.1）。

### 3.2 前端（另开终端）

```powershell
Set-Location web
npm.cmd ci --no-audit --no-fund
npm.cmd run dev -- --host 127.0.0.1
```

- 前端：<http://127.0.0.1:5175/#/market>　｜　接口文档：<http://127.0.0.1:8000/docs>
- 端口固定 5175（`strictPort`，被占用会直接报错，不会静默漂移），`/api` 与 `/uploads` 由 Vite 代理到 8000。

### 3.3 演示账号

`scripts/seed_trade_demo.py` 会在 `.local/trade-demo-accounts.json` 生成本机专属账号（含 `admin` / `buyer` / `finder` 三种角色，密码随机）。**该文件不入库，每人自己生成**；换机器不需要向别人要密码，重跑脚本即可。

---

## 4. 目录地图（前端为主）

```
web/src/
├── api/            # 接口层，按域拆分
│   ├── request.ts  # axios 实例：token 注入、401 处理
│   ├── auth.ts     # 登录、public-config
│   ├── items.ts    # 失物/拾物 CRUD
│   ├── trade.ts    # 交易域：商品、订单、异议、审核（本次新增的核心）
│   ├── admin.ts    # 管理后台（账号、审计）
│   ├── im.ts       # 站内信
│   ├── match.ts    # 匹配
│   └── vision.ts   # 识别
├── components/     # 通用组件
├── composables/    # 组合式函数
├── layouts/        # 主框架布局（侧边栏 + 路由出口）
├── router/         # 路由表，含按角色的守卫（admin 才能进 /admin、/trade-admin）
├── stores/auth.ts  # 登录态，localStorage 键 lf_token / lf_user
├── types/          # 与后端 schema 对齐的类型
├── utils/
└── views/          # 12 个页面
```

交易相关三个页面（本次开发重点）：

| 页面 | 文件 | 角色 | 已实现 |
|---|---|---|---|
| 二手市场 | `views/MarketView.vue` | 所有登录用户 | 列表、搜索、详情（来源拾物/交付负责人/审核信息）、预约购买、提出归属异议 |
| 我的交易 | `views/TradeOrdersView.vue` | 买家/拾得者 | 订单列表、取消预约、确认收货、拾物到期后的流转记录（含「认领截止」） |
| 转售管理 | `views/TradeAdminView.vue` | admin | 扫描到期拾物、编辑草稿（标题/描述/价格/卖家/处置依据）、审核上架、拒绝、下架、归属异议核验 |

后端交易域代码：`app/routers/trade.py`（接口）、`app/services/circulation_service.py`（状态机与业务规则）、`app/models/trade.py`、`app/schemas/trade.py`。

状态机（改代码前务必先读）：

- 商品：`draft → on_sale → reserved → sold / frozen / removed`
- 订单：`pending → completed / canceled`
- 异议：`pending → upheld / rejected / returned`；**认定成立后商品转 `removed`（下架待归还），`frozen` 只在提交异议时设置**

---

## 5. 已完成内容

### 5.1 前端功能

- 保留原有失物招领全部页面（公示栏、发布、我的发布、匹配、消息、交接确认、管理后台）。
- 新增二手市场、我的交易、转售管理三页，均调用真实后端，复用原登录、导航、Element Plus 与青绿色主题。
- 权限隔离：非 admin 访问 `/trade-admin` 会被守卫拦回。
- 图片走 `/uploads` 签名 URL（24h 有效，按小时取整），前端直接使用后端返回的 URL，不做拼接。

### 5.2 前端工程能力

- TypeScript strict 全量通过，源码 0 个 `.js`、0 处 `any` / `@ts-ignore`。
- `npm run build` 通过（约 2s）；`vue-tsc --noEmit` 0 错误。
- Vitest 8 项（`web/src/api/request.test.ts`）：请求拦截、token 注入、错误映射。
- 开发端口与代理目标可被环境变量覆盖（`VITE_PORT` / `VITE_PROXY_TARGET`），不设变量时行为与默认一致 —— 用于另起独立验收栈。

### 5.3 浏览器自动化验收（本次新增，已入库 `e2e/`）

- Playwright 1.65.2，复用系统已安装的 Edge（`channel: 'msedge'`），不下载浏览器。
- 三条用例，约 1 分钟，覆盖完整主线：

| 用例 | 断言要点 |
|---|---|
| `01 买家：市场列表与详情（只读）` | 在售件数文案、卡片含价格与「拾物 #」编号、详情含来源/交付负责人/审核上架 |
| `02 管理员：到期待转售拾物与期限调整入口（只读）` | 候选表格含「认领截止」列、原因码显示中文而非 `already_converted`、非草稿态行的「延长」按钮为禁用、弹窗预填非空 |
| `03 主线（单条串行）` | 预约 → 取消 → 买家联系拾得者 → 管理员扫描到期拾物 → 审核上架（¥19.90，含草稿换图）→ 市场可见 → 流转记录含「认领截止」→ 提出异议 → 商品冻结 → 认定成立 → 商品下架 |

设计取舍（改用例时请保留）：

1. **有状态主线写成单条用例**，不用 `describe.serial` 拆多条 —— 拆开后用例时间会重叠并互相污染。
2. **只读用例必须排在主线之前**：主线会扫描到期拾物并把它们转成草稿，之后库里就没有仍处认领期、可延长的行了，02 的「延长」按钮会全部禁用导致失败。挑行时用 `filter({ has: getByRole('button', { disabled: false }) })`。
3. **商品名不写死**，运行时取首张卡片 / 首行待审草稿 —— 否则被人工操作占走后必然失败。
4. **管理员段自己点「扫描到期拾物」**，不依赖 seed 预置的草稿状态。
5. **消息断言按文案过滤**（`.el-message` + `hasText`），Element Plus 消息存活 3 秒，多条并存会命中多个元素。
6. 截图前等动画结束，否则会拍到半透明遮罩。

### 5.4 仓库与工具链

- 远端已就绪：`git@github.com:jsnjf/campus-lost-found-trade.git`，`main` 已推送，队友按 §3.0 克隆即可。
- `baseline-2026-12-09` 标签指向远端初始提交 `40c82b4`（开工前的快照，便于对比总改动量）。
- 全仓 bundle 备份两份（`E:\CodexWork\backups\`、`D:\CodexWorkBackups\`），含还原说明（推送前的兜底，现已可从远端恢复）。
- `.gitattributes` 固定 `*.bat` / `*.cmd` 为 CRLF（否则 `start` 与括号块会解析失败）。
- 轻量依赖已锁定：`requirements-backend.lock`（pip-compile 生成，53 包，`# via` 溯源）。源文件仍是 `requirements-backend.txt`，改依赖后须重新生成锁，命令在文件头部。
- 全量依赖同源对齐：`requirements.lock` 以 `requirements-backend.lock` 为约束重生成（2026-12-09，P0-4），CI 与 Docker 全量镜像都装它。
- **GitHub Actions 首轮未跑**：仓库是 fork 来的，workflow 默认禁用；`ci.yml` 已加 `workflow_dispatch`，启用与触发三步见 §7.1 的 T11。**这不影响上面「门禁 7/7」的结论**——那些是本地 `gate.bat` 的实测值。
- 文档路径不再写死本机绝对路径，统一"从仓库根目录执行 / `Set-Location web`"。

---

## 6. 怎么验收（三层门禁，从快到慢）

### 6.0 一条命令跑完（推荐）

```powershell
gate.bat                            # 全量：前端 type-check/test/build + ruff + pip-audit + eval + pytest
gate.bat -SkipFrontend              # 只跑后端
gate.bat -SkipPytest -SkipEval      # 快速档（约 15 秒）：lint + 审计 + 前端秒级检查
```

- 退出码 0 / 1，可直接挂 pre-push 钩子。
- `ruff` / `pip-audit` 版本钉在 `requirements-dev.txt`；未安装时脚本会打印安装命令并标记 SKIP（不算失败，但门禁不完整）。
- 脚本本体是 `scripts/gate.ps1`（UTF-8 BOM + CRLF，注释中文，输出 ASCII）；`gate.bat` 只是 Bypass ExecutionPolicy 的入口——大量 Windows 机器默认 `Restricted`，直接执行 `.ps1` 会被安全策略拒绝。
- pytest 带 `--basetemp=.local/pytest-tmp`：既避免往系统临时目录写几百个文件，也避免某些环境对批量删除的拦截导致「测试全绿但退出码 1」（踩过）。

### 6.1 秒级：每次改动前端都跑

```powershell
Set-Location web
npm.cmd run type-check
npm.cmd run test
npm.cmd run build
```

### 6.2 分钟级：改动了交易主线再跑

前置条件（缺一不可）：

1. `.local/trade-demo-accounts.json` 存在（跑过 `seed_trade_demo.py`）。
2. 有一套**独立的**验收栈，不要和日常开发实例共用库 —— 后台 worker 会在服务启动 1 秒后扫描到期拾物并自动建草稿（`app/services/circulation_service.py:80`），共享库时"待审核"列表会在跑测途中变化；人工点页面也会和自动化抢同一件商品。
3. 关闭限流（用例要登录 6~7 次，登录限流是 5 次/分钟，必触发 429）。

```bash
# 终端 1：准备独立库 dev.e2e.db（3 件商品、订单 0）
bash e2e/prepare-e2e-db.sh

# 终端 2：独立后端 8001，关掉会写数据的后台任务与限流
DATABASE_URL="sqlite:///./dev.e2e.db" DEBUG=true PYTHONUTF8=1 \
CIRCULATION_WORKER_ENABLED=false MAINTENANCE_ENABLED=false \
RECOGNITION_WORKER_ENABLED=false RATE_LIMIT_ENABLED=false \
./.venv/Scripts/python.exe scripts/run_backend.py --host 127.0.0.1 --port 8001

# 终端 3：独立前端 5176 → 8001
cd web && VITE_PORT=5176 VITE_PROXY_TARGET=http://127.0.0.1:8001 npm.cmd run dev

# 终端 4：跑用例（--no-install 避免 npx 联网解析，从 3.5 分钟降到 3 秒）
cd e2e && npm install          # 首次
E2E_BASE_URL=http://127.0.0.1:5176 npx --no-install playwright test --workers=1 --reporter=list
```

- 首次使用 `e2e/` 需 `npm install`（只装 `@playwright/test`，不下载浏览器）；Windows 上跑 `.sh` 需要 Git Bash。
- 截图落在 `e2e/shots/`，报告在 `e2e/playwright-report/`，均已被 `e2e/.gitignore` 忽略。
- 换账号文件：`E2E_ACCOUNT_FILE=/path/to/accounts.json`。
- 复位日常演示库（回到 2 在售 / 1 待审 / 1 公示中）：先停 8000，再 `bash e2e/reset-demo.sh`。

### 6.3 重量级：改后端再跑

```powershell
gate.bat -SkipFrontend         # 等价于下面四步，推荐用这个
.venv\Scripts\python.exe -m pytest -q --basetemp=.local\pytest-tmp   # 523 passed / 8 skipped，约 124 秒
.venv\Scripts\python.exe -m ruff check app tests
.venv\Scripts\pip-audit.exe
.venv\Scripts\python.exe evaluation\run_eval.py
```

评测门禁：主集 F1 需 ≥ 76（阈值来自 config `EVAL_FAIL_UNDER`），当前 **78.0%**。红线定义见 `ACCEPTANCE.md`。

### 6.4 重新生成全量锁（改依赖后必读）

`requirements.lock` 不是手写的，是 `pip-compile` 算出来的。**必须带 `--constraint requirements-backend.lock`**，否则后端包会漂回旧版本——这就是 P0-4 要修的病根。

```cmd
cd /d E:\CodexWork\campus-lost-found-trade
set PYTHONUTF8=1
.venv\Scripts\python.exe -m pip install pip-tools
.venv\Scripts\pip-compile.exe --allow-unsafe --no-strip-extras ^
  --constraint requirements-backend.lock ^
  --output-file requirements.lock requirements.txt
```

三个参数各有用途，少一个都会出问题：

- `--constraint requirements-backend.lock`：让全量锁服从「后端实际验证过的那一套」
- `--no-strip-extras`：钉住当前行为。pip-tools 8.0 起 `--strip-extras` 变默认，届时 `uvicorn[standard]` 会被拆成不带 extras，同样命令会产出无意义的大 diff
- `PYTHONUTF8=1`：`requirements.txt` 里有中文注释，pip-compile 在 Windows 默认按 GBK 读文件，会抛 `UnicodeDecodeError`

**只改某个包（不打散其他 pin）**，别加 `--upgrade`（那是全量升，ML 那堆会一起动），用定向升级：

```
.venv\Scripts\pip-compile.exe --allow-unsafe --no-strip-extras ^
  --constraint requirements-backend.lock ^
  --upgrade-package filelock --upgrade-package setuptools ^
  --output-file requirements.lock requirements.txt
```

**坑 1：本机 HTTPS 到 github.com 不通，但 SSH 通。** `requirements.txt` 里有 `git+https://github.com/openai/CLIP.git`，pip 会真的去 clone，HTTPS 一断就报 `schannel: server closed abruptly` / `CONNECT tunnel failed, response 502`，整个命令失败。不必改 `requirements.txt`，用 git 的 URL 重写把这次命令内的 https 临时导到 SSH：

```cmd
set GIT_TERMINAL_PROMPT=0
set GIT_CONFIG_COUNT=1
set GIT_CONFIG_KEY_0=url.git@github.com:.insteadOf
set GIT_CONFIG_VALUE_0=https://github.com/
```

这三个变量只对当前窗口生效，不改任何配置文件；`pip-audit` 装包时同样会走到 git，也需要它们。

**坑 2：生成后必查三件事**

```
git diff requirements.lock            # 只该动后端包，torch/numpy/ultralytics 一行都不该变
findstr /i "index-url" requirements.lock   # 有就删掉，pip-compile 会写回本机镜像行
findstr "^pillow==" requirements.lock      # 必须还是 13.0.0
```

**坑 3：`uvicorn[standard]` 在 Linux 上会额外拉 `uvloop`**，而 uvloop 不在 lock 里（Windows 上生成时装不了它），所以 CI 装的包比 lock 多一个。功能无影响（asyncio 事件循环照跑），要彻底消除得改用 `--strip-extras`，届时需重跑一轮全量验证——目前按「已知偏差」接受。

---

## 7. 待完成工作

> **当前排期说明（2026-12-09 22:15 重排）**：P0 与 P1 已全部完成，远端 `main` 已推送、可用 SSH 克隆，本地门禁 7/7 全绿。**「拦着别人的活」已经没有了**，剩下的都是「验证」和「增强」——但验证项里有三个是交付说明里必须讲清楚的，所以按风险重排如下。

### 7.1 当前待办（按风险排序）

> 编号说明：`T1–T11` 是**现在要做的事**；下方的 `P0-x` / `P1-x` 是**已完成项**的归档编号，两者不是一套，别混。

**P0 · 影响交付可信度——先弄清「哪个才是真的」**

| # | 事项 | 具体位置 | 现状（2026-12-09 实测） | 做完的标准 |
|---|---|---|---|---|
| **T1** | 两个后端 Dockerfile 打架，而「一键起」走的是**非锁定**路径 | `docker-compose.yml` 的 backend 写 `build: .`，默认取 `Dockerfile`（装 `requirements.txt` + 启动跑 `seed.py`）；`compose.backend.yml` 取 `Dockerfile.backend`（装 `requirements-backend.lock` + 启动跑 `alembic upgrade head`） | 两套编排会起出两个不同的后端；`Dockerfile` 里 `pip install torch torchvision` **不带版本号**，构建结果取决于当天 PyPI 有什么。P0-2 当时只把锁推进了 `Dockerfile.backend`，真正被 `docker compose up` 调用的那个没改 | 后端只保留一个镜像定义；`docker compose config` 与 `compose.backend.yml` 装同一把锁、启动命令一致；`deploy.md` / `CONTRIBUTING.md` 指向同一个文件，另一个删掉或明确标注用途 |
| **T2** | `docs/deploy.md` 三处口径已过期 | 文件头「最后核对 2026-09-24（v16）……测试基线：411 用例（409 通过 / 2 跳过，**CI 门禁**）」；§1 让人装 `pip install -r requirements.txt` | 用例数实际 **523 passed**；**CI 从未跑过**，不能写「CI 门禁」；`requirements.txt` 是范围约束的源文件，和 P0-2/P0-4 的装锁决策相反 | 头部核对日期改 2026-12-09、基线写 523 passed；装依赖改成装锁；全文不再出现「CI 门禁」；§5 的 compose 说明与 T1 的结论一致 |
| **T3** | 镜像从没构建过（全项目唯一零门禁覆盖的环节） | `Dockerfile` / `Dockerfile.backend` / `docker-compose.yml` / `compose.backend.yml` 齐备但没跑过；`docker version` 报 `failed to connect to the docker API at npipe://...dockerDesktopLinuxEngine` | 本地一直是 `vite dev` + `uvicorn` 直连，容器路径的坑一个都没暴露：uid=1000 对挂载卷的写权限、alembic 在容器内的相对路径、`COPY . .` 会不会带上 `.venv`、`.` 与 `web/` 两个构建上下文 | 启动 Docker Desktop 后 `docker compose build` 成功、`up -d` 后后端 `/health` 与前端首页都能访问；把镜像体积、首次构建耗时、遇到的坑写进 `deploy.md` §5 |

**P1 · 影响用户所见与后续协作**

| # | 事项 | 具体位置 | 现状 | 做完的标准 |
|---|---|---|---|---|
| **T4** | 真实 MySQL 路径未验证 | `tests/db_tests/`；本机 3306 端口无监听 | 523 条 pytest 里这一组是 **skip**，实际跑的是 SQLite。CI 里那个 `mysql:8.0` service 原本就是补这条路径的，而 CI 还没跑过 | 起 MySQL（容器即可）后该组不再 skip 且全绿；与 T3 一次 compose 就能同时拿到 |
| **T5** | e2e 只守了交易主线 | `e2e/specs/` 下只有 `trade-flow.spec.ts`，3 条用例（市场只读 / 期限入口只读 / 主线串行） | 登录、发布、匹配、消息、管理端**零守卫**。`CONTRIBUTING.md` 自己写着「动这些页面前建议先补冒烟用例，否则改坏了不会有人告诉你」 | 至少补 2–3 条冒烟：登录（含路由守卫那条坑）、发布拾物、消息收发；同步 `docs/frontend-demo.md` 与 `web/readme_frontend.md` 里的用例数 |
| **T6** | 模型识别 100% 降级 | `weights/` 目录不存在；`torch` / `ultralytics` / `clip` / `onnxruntime` 四个 `importlib.util.find_spec` 全 `False` | 降级不报错、不中断业务闭环，但**论文卖点（YOLO 检测 + CLIP 匹配）在演示时是不存在的**。恢复要装 CPU 版 torch（约 200MB）+ 下 CLIP/YOLO-World 权重 + 核对分类映射与提示词 | 识别接口返回真实分类而非降级标记；`weights/` 与下载脚本在文档里对得上；网络不稳时这条只能等 |

**P2 · 体验补齐（PRD 挂着，不阻塞交付）**

| # | 事项 | 位置 | 来源 |
|---|---|---|---|
| **T7** | 会话最后一条消息预览 | `MessagesView.vue`、`IMSessionListItem`（需后端回 `last_message_preview`） | `docs/prd/v5_incremental_prd.md` P2-C1 |
| **T8** | 「我的消息」未读角标 | `AppLayout.vue`、`router/index.ts`（`NAV_ITEMS` 项加 `badge`） | 同上 P2-C2 |
| **T9** | 招领成功反馈提示 | `MessagesView.vue`：点完提示「已归档至我的匹配-已完成」 | 同上 P2-C3 |
| **T10** | 临近失效提醒 | `ItemCard.vue`、`MyPublishView.vue`：`N<=7` 时红字改警示样式 | `docs/prd/v7_incremental_prd.md` P2-C1 |

T7–T10 **不违反** §7.4 的「不要顺手做」——那里禁的是交易聊天 / 在线支付 / 推荐 / 检索重构 / Uni-app，这四条属于 PRD 里排期靠后的体验项。

**P3 · 等外部条件**

| # | 事项 | 怎么解 |
|---|---|---|
| **T11** | GitHub Actions 首轮 | Actions 页点「I understand my workflows, go ahead and enable them」→ 左侧选 **CI** → **Run workflow**。**启用不会补跑历史提交**，必须手动触发或推新提交。它真正补的是 T3/T4 的「Linux 环境」与「Linux 装锁」两块验证，不是独立价值 |

**推荐顺序**：`T1 + T2`（纯文件改动，不需要 Docker、不需要网络，可立刻做）→ `T3 + T4`（一次 compose 拿到两个结论）→ `T5` → `T6`（等网络）→ `T7–T10` 挑着做 → `T11` 随时插。

### 7.2 已完成 · P0（归档，保留处理方式备查）

| # | 事项 | 具体位置 | 为什么 |
|---|---|---|---|
| ~~P0-1~~ | ~~推送 GitHub 并让队友克隆~~ → **已完成（2026-12-09）** | 远端 `git@github.com:jsnjf/campus-lost-found-trade.git`，`main` 已推送（持续追加提交，用 `git log` 看最新）；基线标签 `baseline-2026-12-09` 指向远端初始提交 `40c82b4` | 实际做法：远端原本只有 1 个初始提交，内容与本地根快照一致（只多两个误入库的 SQLite 残留），因此用 `git rebase --onto origin/main 443e547` 把本地 18 个提交整体重接上去，零冲突，再把残留 `git rm --cached` 掉。已用全新克隆验证：450 个文件、无 `.db-wal`。队友用 `git clone git@github.com:jsnjf/campus-lost-found-trade.git` 即可（私有仓库需先在 Settings → Collaborators 邀请） |
| ~~P0-2~~ | ~~锁后端依赖版本~~ → **已完成（2026-12-09）** | 新增 `requirements-backend.lock`（53 包，与已验证环境 0 版本差异）；`README` / `start_site.bat` / `Dockerfile.backend` / 本文安装命令统一改为装锁 | 遗留已在 P0-4 收口（全量锁重生成对齐） |
| ~~P0-4~~ | ~~统一两把锁的核心版本~~ → **已完成（2026-12-09）** | `requirements.lock` 以 `requirements-backend.lock` 为约束重新生成；CI 装 `requirements-dev.txt`、撤掉 nltk 豁免 | 后端 32 个包对齐到 0.166 系，ML 那一片（torch/torchvision/ultralytics/numpy）零变化；`filelock 4.0.3→4.4.1`、`setuptools 84.0.0→84.2.1` 修掉新披露漏洞；pip-audit 零豁免 0 漏洞；门禁 7/7。**重生成方法见 §6.4**（本机 HTTPS 到 GitHub 不通，需 SSH 重写，坑记在那里） |
| ~~P0-3~~ | ~~跑完整门禁~~ → **已完成（2026-12-09）** | `gate.bat` 一条命令跑完：ruff 全绿 / pip-audit 0 漏洞 / eval F1 78.0% / pytest 523 passed / 前端 8 passed + build 1.7s | 顺带修掉 pip-audit 报出的 42 个 Pillow 漏洞（12.3.0 → 13.0.0），并因 Pillow 13 移除私有 `_getexif` 修了 `app/utils/exif.py` |

### 7.3 已完成 · P1（归档）

| # | 事项 | 具体位置 | 说明 |
|---|---|---|---|
| ~~P1-1~~ | ~~修「全部商品」筛选框显示英文 `Select`~~ → **已完成（2026-12-09）** | `TradeAdminView.vue`：`value=""` 改为哨兵值 `'all'`，查询层再转回空串；`App.vue`：加 `ElConfigProvider :locale="zhCn"` | 空串 value 会让 el-select 回退到 placeholder。顺带补全中文语言包——分页器、日期控件此前也是英文。回归守卫：`e2e/specs/trade-flow.spec.ts` 断言筛选后必须显示「全部商品」 |
| ~~P1-2~~ | ~~修自动草稿带着内部命名上架~~ → **已完成（2026-12-09）** | `circulation_service.py` 新增 `draft_title()`：标题不再写死「待审核：{分类}」，改为取拾物描述首句（去 `【…】` 标注，4–24 字），否则退回分类名 | 旧的固定前缀在管理员不改标题时会原样出现在市场。描述里「图片为演示占位图」的问题随 P1-3 换图入口一并解决（管理员现在能换图）。回归守卫：`tests/test_circulation.py` 6 组参数化用例 + 市场侧断言不含「待审核」 |
| ~~P1-3~~ | ~~草稿图片替换入口~~ → **已完成（2026-12-09）** | 后端接口 `POST /admin/products/{id}/images` 早已存在，前端补入口：`TradeAdminView.vue` 草稿弹窗内 `el-upload` + 「上传并替换」 | 后端是**整组替换**而非追加，所以一次提交选中的 1–9 张。`tradeApi.uploadDraftImages` 走 FormData。回归守卫：`tests/test_circulation.py` 覆盖替换/超 9 张/非管理员/已上架四条，e2e 主线真实上传一张图并断言 toast |
| ~~P1-4~~ | ~~公示期限调整入口~~ → **已完成（2026-12-09）** | `TradeAdminView.vue` 新增「到期待转售拾物」标签页（数据来自 `GET /admin/circulation/candidates`）+「延长认领期限」弹窗（`POST /admin/found-items/{id}/claim-deadline`） | 候选列表本身只含**已过期**的拾物，天然就是"待转售 / 待延期"队列。弹窗预填「当前截止 + 15 天」，只允许未来时间；后端仍强制"只能延长"。已进入交易处置的拾物按钮直接禁用（`canExtend()` 只看 `stage` 是否 claiming/draft），避免点出必失败的操作。原因码补了中文映射（`reasonLabels`），不再显示 `already_converted` 这类内部串 |
| ~~P1-5~~ | ~~交易订单页接「联系对方」~~ → **已完成（2026-12-09，采用方案 A）** | `app/schemas/trade.py`（OrderOut 补 `source_found_id`）、`app/routers/trade.py`（订单列表/详情 join products）、`web/src/views/TradeOrdersView.vue`（「联系拾得者」按钮 + `ContactDialog`） | 走方案 A：复用 `found_id` 拾物会话，UI 文案明确写「联系拾得者」而不是语焉不详的「联系对方」。**已知限制**：若管理员把交付负责人指定成非拾得者，买家聊的仍是拾得者；真出现这种运营需求时再走方案 B（给 `im_session` 加 `product_id` 维度 + 迁移，对端取 `order.seller_id`）。只对买家显示按钮：拾物会话的发起方固定记为失主侧，交付负责人自己发起会变成自聊 |

### 7.4 明确不做（不要顺手做）

- 交易专属聊天（现有站内信是通用消息，交易聊天需单独设计）
- 在线支付
- 商品推荐
- RepVGG + Triplet 检索重构、双通道 Transformer、Uni-app 跨平台 —— 已在 `docs/roadmap_pending.md` 记录为"用户决定不做"

### 7.5 环境类遗留（非代码）

- 真实 YOLO / YOLO-World / CLIP 权重未部署（未装 torch / ultralytics），识别走降级逻辑，不影响人工处理与交易闭环。恢复步骤见 T6。
- Docker 引擎未运行，部署文件齐备但未构建镜像、未云端发布。见 T1 / T3。
- GitHub Actions 首轮未跑（fork 仓库默认禁用 workflow，且当时网络不稳）。**不阻塞交付**：CI 的每一步（ruff / pip-audit / 评测门禁 / pytest / vue-tsc / vitest）本地 `gate.bat` 都跑过且 7/7 全绿，见 §6.0；README 也只写「以 Actions 页面为准」。触发方式见 T11。

---

## 8. 已知问题与坑（都踩过，别重复踩）

### 8.1 后端

- **`SessionLocal` 配置了 `autoflush=False`**。`lock_product()` / `source_product()` 用 `populate_existing=True` 重读行，**内存里未 flush 的修改会被旧快照覆盖**。写 seed 或服务代码时，改完字段要显式 `db.flush()` 再调用这类函数（`scripts/seed_trade_showcase.py` 就栽过，报"请补全标题、描述、图片、价格、卖家和处置依据"）。
- **后台 worker 会改数据**：`circulation_worker` 启动 1 秒后即扫描到期拾物并建草稿，之后每 300 秒一次；`maintenance_worker` 会清理孤儿图片。做验收或演示前，要么关掉（`CIRCULATION_WORKER_ENABLED=false`），要么接受列表会变。
- **登录限流 5 次/分钟**，自动化跑主线必触发，验收栈要设 `RATE_LIMIT_ENABLED=false`。
- **Pillow 13 移除了私有 `_getexif`**。`app/utils/exif.py` 原用 `getattr(img, "_getexif", lambda: None)()` —— 升级后不报错、不抛异常，只是**静默返回 None**，EXIF 时间/GPS 全部丢失且测试全绿。已改为公开 `getexif()`，GPS 子 IFD 走 `get_ifd(0x8825)`，并且 `_to_degrees` 兼容 `IFDRational`（`get_ifd` 返回有理数对象，旧 `_getexif` 返回 `(分子,分母)` 元组）。改动这类「有默认值兜底」的代码时，测不出问题不代表没问题。
- **pytest 收尾会批量删系统临时目录**。某些环境对这类删除有拦截，表现为「测试全绿但退出码 1、没有汇总行」。用 `--basetemp=.local/pytest-tmp` 把临时文件留在仓库内即可。

### 8.2 前端

- **路由守卫会把 `/login` 重定向回业务页**。自动化里切换账号前必须先 `localStorage.clear()` 再 `reload()`，否则登录页根本打不开。
- **Element Plus 消息存活 3 秒**，多条同类消息并存时 `.el-message--success` 会命中多个元素（严格模式报错），断言要按文案过滤。
- **对话框/下拉有过渡动画**，关闭瞬间仍有遮罩拦截点击，等待需 10 秒级而非默认 5 秒。

### 8.3 Windows / 脚本

- **`chcp 65001` 与 UTF-8 中文 `echo` 混用会拆行**，批处理里的中文输出会被截断成 `'端地址'`。启动脚本已全部改为 ASCII 输出。
- **`timeout /t` 会被 Git 的 coreutils 抢占**（报 `invalid time interval`），改用 `ping -n` 等待。
- **`.bat` 必须 CRLF**，LF 会让 `start` 与括号块解析失败；已在 `.gitattributes` 固定。
- **多数 Windows 默认 `ExecutionPolicy=Restricted`**，双击或在终端里执行 `.ps1` 会被直接拒绝（`UnauthorizedAccess`）。`gate.bat` 用进程级 `-ExecutionPolicy Bypass` 调起 `scripts/gate.ps1`，不改系统设置。
- **`.ps1` 需要 UTF-8 BOM**（Windows 5.1 宿主无 BOM 时按 ANSI 解析，中文注释会乱码甚至语法报错）；同时脚本对外输出保持 ASCII——中文控制台与管道捕获的编码不一致，重定向到文件会花屏。
- 从 PowerShell 工具里 `cmd /c` 或 `bash script.sh` 可能被策略拦截，改用 Git Bash 直接执行。

### 8.4 验收环境的一个已知现象

服务启动后 1~2 分钟内，曾多次观察到有**第二套相同业务操作**写入隔离库（目标商品与本轮用例不同，但请求序列完全同构）。已确认不是本用例产生，也未能定位到持有进程，怀疑是残留的浏览器/测试客户端自动重放。

**不影响结论**：用例的"商品名不写死 + 管理员自行扫描"设计让它自愈，连续三轮均通过。若你遇到无法解释的数据变化，先确认没有其他标签页或进程连着 8001 / 5176，再重跑 `prepare-e2e-db.sh`。

---

## 9. 协作约定

- 分支：`main` 保持可运行；功能走 `feature/xxx`，提 PR 后由另一人看一遍再合。详见 `CONTRIBUTING.md`。
- 提交信息用 `feat:` / `fix:` / `docs:` / `chore:` 前缀，正文写清"改了什么、为什么、怎么验证"。
- **不要提交**：`.env`、`.local/`、数据库文件、`uploads/`、`node_modules`、`dist`、模型权重。
- 接口变了要同步 `docs/openapi.json`（`scripts/export_openapi.py` 生成）与 `docs/backend-integration.md`。
- 数据库结构变了要加 Alembic 迁移，不要手改表。

---

## 10. 变更记录

| 日期 | 变更 | 涉及文件 | 验证 |
|---|---|---|---|
| 2026-12-09 | 建立本地 git 基线，全仓备份 | 437 文件，tag `baseline-2026-12-09` | `git bundle verify` 通过 |
| 2026-12-09 | 修正文档中的本机绝对路径；修复演示数据脚本的 flush 缺失 | 6 处文档、`scripts/seed_trade_showcase.py` | 演示数据生成成功 |
| 2026-12-09 | 重写 `start_site.bat`；固定批处理 CRLF | `start_site.bat`、`.gitattributes` | 实测两端口仅监听 127.0.0.1 |
| 2026-12-09 | 前端端口/代理支持环境变量覆盖 | `web/vite.config.ts` | build 通过，默认行为不变 |
| 2026-12-09 | 浏览器验收跑通（2 用例 / 13 截图），工程迁入 `e2e/` | `e2e/**` | `2 passed (51s)`，迁移后复跑仍通过 |
| 2026-12-09 | 建立本交接文档 | `docs/team-handoff.md` | — |
| 2026-12-09 | 锁定轻量后端依赖，四条安装路径改锁 | `requirements-backend.lock` 等 | 锁与实装 0 差异；从零 dry-run 通过；pytest 510 passed |
| 2026-12-09 | 门禁固化：`gate.bat` + `scripts/gate.ps1` + 钉版本的 `requirements-dev.txt` | 上述三文件、`.gitattributes`（`*.ps1` CRLF） | 全量跑通：ruff / audit 0 漏洞 / F1 78.0% / 523 passed / 前端 8 passed |
| 2026-12-09 | 修 Pillow 42 个已知漏洞（12.3.0 → 13.0.0），并修其引发的 EXIF 静默失效 | `requirements*.txt`、两个 lock、`app/utils/exif.py` | 手工构造带 GPS 的 EXIF 样本验证通过；pytest 523 passed |
| 2026-12-09 | 修「全部商品」筛选框英文 `Select`，补全 Element Plus 中文 locale | `web/src/App.vue`、`web/src/views/TradeAdminView.vue`、`e2e/specs/trade-flow.spec.ts` | type-check 0 错误；build 通过；e2e 加回归断言 |
| 2026-12-09 | 草稿换图入口（P1-3）：弹窗内 `el-upload` + 「上传并替换」 | `web/src/views/TradeAdminView.vue`、`web/src/api/trade.ts`、`web/src/trade.css`、`e2e/specs/trade-flow.spec.ts` | 后端 4 组新断言全绿；e2e 真实上传一张 PNG 后照常上架，`2 passed (52.5s)` |
| 2026-12-09 | 默认标题去内部前缀（P1-2）：新增 `draft_title()` | `app/services/circulation_service.py`、`tests/test_circulation.py`、`e2e/prepare-e2e-db.sh`（注释） | 6 组参数化用例 + 市场侧断言；`test_circulation.py` 36 passed |
| 2026-12-09 | 公示期限调整入口（P1-4）：新增「到期待转售拾物」标签页 + 延长弹窗 | `web/src/views/TradeAdminView.vue`、`web/src/api/trade.ts`、`e2e/specs/trade-flow.spec.ts` | 新增只读 e2e 用例；全量 `3 passed (59.5s)`；原因码补中文映射 |
| 2026-12-09 | 订单页接「联系拾得者」（P1-5，方案 A）：`OrderOut` 补 `source_found_id` | `app/schemas/trade.py`、`app/routers/trade.py`、`web/src/api/trade.ts`、`web/src/views/TradeOrdersView.vue`、`web/src/views/ContactDialog.vue`、`tests/test_circulation.py`、`e2e/specs/trade-flow.spec.ts` | 三处接口断言 `source_found_id` 指回来源拾物；e2e 真实开对话框 `3 passed (1.0m)`；门禁 7/7，pytest 523 passed |
| 2026-12-09 | 推送到 GitHub（P0-1）：`rebase --onto origin/main 443e547` 重接 18 个提交 | 远端 `main` = `4590f30`；清理 `tests/_mvp_qa_3264.db-wal/-shm`；`baseline-2026-12-09` 改指 `40c82b4` 后推送 | `ssh -T` 认证通过；全新克隆验证 450 文件、无 `.db-wal`；`git status -sb` 与远端一致 |
| 2026-12-09 | 手册补「队友怎么拿代码」一节（原 §3 直接从本地装依赖讲起，缺克隆步骤） | `docs/team-handoff.md`：新增 §3.0；§1 现状与 §5.4 仓库状态同步更新 | 含一次性 SSH 准备、克隆/日常同步命令、四种拉取失败现象对照表、HTTPS 不通的环境提示 |
| 2026-12-09 | 两把锁对齐（P0-4）：`requirements.lock` 以轻量锁为约束重生成 | `requirements.lock`、`.github/workflows/ci.yml`、`requirements-dev.txt`、`scripts/gate.ps1`、`ACCEPTANCE.md` | 32 个包全为后端、ML 零变化；`filelock→4.4.1`/`setuptools→84.2.1` 清零新披露漏洞；撤 nltk 豁免后零豁免 0 漏洞；门禁 7/7。新增 §6.4 记录重生成方法与 SSH 重写坑 |
| 2026-12-09 | 清文档债：`CONTRIBUTING.md`「当前可接手内容」还列着已做完的活；`frontend-demo.md` / `readme_frontend.md` 写 `.local/e2e` + 「2 条用例」 | `CONTRIBUTING.md`、`docs/frontend-demo.md`、`web/readme_frontend.md`、`docs/implementation-progress.md`（仅加注记） | 用例数统一为 3、路径统一为 `e2e/`；`implementation-progress.md` 的历史记录保留原文只加一句注记指向后续扩展 |
| 2026-12-09 | GitHub Actions 启用受阻（fork 默认禁用 workflow），补手动触发入口 | `.github/workflows/ci.yml`（加 `workflow_dispatch`）、`README.md`「验证与上传范围」、`docs/team-handoff.md` §5.4 / §7.5 | YAML 解析通过（两 job / 7+6 步）；`type-check`、`test` 脚本在 `web/package.json` 均存在；`pip_audit==` 的下划线写法经核实是该包 METADATA 的 `Name` 原样，`-`/`_` 等价，不构成 Linux 风险 |
| 2026-12-09 | **§7 重排**：原「待办队列已清空」不准确（容器化/MySQL/模型三块从未验证），改为 T1–T11 分级清单 | `docs/team-handoff.md` §1、§2、§5.4、§7（新增 7.1，原 P0/P1 归入 7.2/7.3 归档） | 每条带「现状（实测）」与「做完的标准」；排序依据写在 §7.1 开头，历史编号 P0-x/P1-x 与 T-x 明确区分 |
