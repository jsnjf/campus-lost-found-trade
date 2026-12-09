# campus-lost-found-trade

校园失物招领与到期转售平台。以失物招领为主工程，整合商品、审核和线下交易。

**拾物公示 → 到期自动草稿 → 管理员审核上架 → 买家预约 → 线下交付 → 确认完成，保留拾物来源。**

## 当前实现

- FastAPI 后端：期限与保管条件检查、唯一来源草稿、审核、订单、归属异议、来源追溯，统一原账号和 JWT。
- Vue 3 前端：保留原失物招领页面，新增二手市场、我的交易和转售管理 Demo，调用真实后端。
- 模型调用链保留，真实 YOLO / YOLO-World / CLIP 权重尚未部署验证。
- 交易专属聊天已接通：公示栏、匹配页、订单页都能发起站内联系（订单页复用拾物会话，对端是拾得者）；在线支付和商品推荐尚未实现。
- 管理员侧已有草稿换图、认领期限延长入口。

## 首次运行（Windows PowerShell）

建议 Python 3.12、Node.js 22.20.0。先克隆仓库，下面命令从仓库根目录执行：

```powershell
git clone git@github.com:jsnjf/campus-lost-found-trade.git
cd campus-lost-found-trade
```

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-backend.lock
$env:DEBUG = 'true'
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/run_backend.py --prepare-only
.venv\Scripts\python.exe scripts/seed_trade_demo.py
.venv\Scripts\python.exe scripts/seed_trade_showcase.py
.venv\Scripts\python.exe scripts/run_backend.py --port 8000
```

安装用 `requirements-backend.lock`（pip-compile 生成的精确版本，53 个包），不要直接用 `requirements-backend.txt`——后者只是范围约束，装出来会随发布时间漂移。两者关系与再生成命令见 `requirements-backend.txt` 头部注释。

启动器首次生成本机 `.env` 和随机 JWT 密钥并迁移数据库。演示账号密码保存在 `.local/trade-demo-accounts.json`，每个人独立生成，不随仓库共享。本地演示使用 SQLite，正式 MySQL 配置见后端文档。

另开终端，进入仓库根目录后执行：

```powershell
Set-Location web
npm.cmd ci --no-audit --no-fund
npm.cmd run dev -- --host 127.0.0.1
```

- 前端：http://127.0.0.1:5175/#/market
- 接口文档：http://127.0.0.1:8000/docs
- 演示物品为虚构数据，操作会保存到数据库；脚本重复执行不重置已有记录。

提交前跑一次门禁（前端 type-check / 单测 / 构建 + ruff / pip-audit / 评测 / pytest）：

```powershell
gate.bat                      # 全量，约 3 分钟
gate.bat -SkipPytest          # 快速档，约 15 秒
```

`ruff` / `pip-audit` 的版本钉在 `requirements-dev.txt`；两者未安装时脚本会提示安装命令并标记 SKIP。详见 [团队交接 · 6.0](docs/team-handoff.md)。

## 文档

- [团队交接：当前进度、验收方式与待办](docs/team-handoff.md) ← **接手先读这个**
- [前端 README](web/readme_frontend.md)
- [后端入口](README.backend.md) / [接口与部署](docs/backend-integration.md)
- [Demo 体验](docs/frontend-demo.md)
- [团队协作：commit、push 与 Pull Request](CONTRIBUTING.md)
- [开发与验证记录](docs/implementation-progress.md)
- [OpenAPI](docs/openapi.json)

文档中的命令统一从仓库根目录执行，不再写死本机绝对路径；`docs/implementation-progress.md` 里出现的 `E:\CodexWork\tools\mysql` 等属于维护者本机的历史验证记录，仅作参考，不代表当前环境。

## 验证与上传范围

此前本地已完成后端回归、真实 MySQL 定向验证、前端类型检查、构建、HTTP 联调，以及交易主线的浏览器自动化验收（`e2e/`，3 条用例，含草稿换图与期限入口）；本地门禁已全绿（ruff、pip-audit 0 漏洞、评测主集 F1 78.0%、pytest 523 passed、前端 type-check / 单测 / 构建）。代码已推送到远端 `main`（SSH 可克隆），云端部署尚未完成。GitHub Actions 首轮**未跑**（仓库是 fork 来的，workflow 默认禁用；`ci.yml` 已加 `workflow_dispatch`，启用与触发方法见交接手册 §7「环境类遗留」），所以上面列的是**本地门禁**的实测结果，云端结果以 Actions 页面为准。

仓库包含源码、迁移、测试、依赖声明、配置模板和文档，不包含 `.env`、账号密码、数据库、上传图片、模型权重、虚拟环境、`node_modules` 和构建产物。上游论文图、导出样例和旧验收附件也不进入本项目首个提交。

## 开源来源

- 主工程：[chtgogogo/campus-lost-found-system](https://github.com/chtgogogo/campus-lost-found-system)，参考版本 `7a59cb18c22f1027c47c81ed48469540730d6432`。
- 交易参考：[Ringo538/campus-secondhand-platform](https://github.com/Ringo538/campus-secondhand-platform)，参考版本 `361db1c1260d8eea385ee653cbafaeb69af447fd`。

保留原 [LICENSE](LICENSE) 和 [第三方许可说明](docs/third-party-notices.md)。本仓库从整合后的源码快照开始记录；原作者贡献不因新建仓库而改变，项目报告应区分复用与新增实现。
