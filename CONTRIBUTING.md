# 团队协作说明

## 权限与克隆

仓库所有者在 GitHub `Settings → Collaborators` 邀请组员，组员接受邀请后才能访问私有仓库或直接推送。公开仓库也不代表所有人都有写权限。

```powershell
git clone git@github.com:jsnjf/campus-lost-found-trade.git
Set-Location campus-lost-found-trade
```

依赖、数据库、模型和演示账号按 README 在自己电脑上准备，Git 不同步其他人的本机环境。**先读 [`docs/team-handoff.md`](docs/team-handoff.md)**——那里记录了当前进度、验收命令和待办，是接手的第一站。

## 开发与上传

先确保工作区没有未处理修改，再同步并创建功能分支：

```powershell
git switch main
git pull --ff-only origin main
git switch -c feature/product-image-upload
```

前端修改在 `web` 下执行类型检查、测试和构建；改到交易主线时再跑浏览器验收；后端修改运行相关 pytest。数据库结构变化增加迁移，接口变化同步文档。

```powershell
Set-Location web
npm.cmd run type-check
npm.cmd run test
npm.cmd run build
```

```powershell
git status
git diff
git add web/src/views/TradeAdminView.vue
git commit -m "feat: add draft image upload"
git push -u origin feature/product-image-upload
```

分支名和 `git add` 的文件路径按实际修改替换。**commit 仅保存在本机，push 才上传 GitHub。** 上传后在 GitHub 创建 Pull Request，目标为 `main`，写明改动和验证结果，由组员查看后合并。

合并后其他成员要 `git pull` 才会取得更新。有写权限的成员可直接推送主分支，但推荐功能分支和 Pull Request。这是协作建议，不代表已经配置强制分支保护。不要强制推送共享主分支；遇到冲突应获取远端更新并处理冲突，不能覆盖队友代码。

## 不提交的文件

- `.env`、访问令牌、真实密码和 `.local` 演示账号文件。
- 数据库及导出、用户上传图片、个人资料。
- `.venv`、`node_modules`、`dist`、日志和缓存。
- 模型权重、训练数据；提交加载代码、依赖与获取说明即可。

配置模板可以提交，真实配置各自在本机生成。提交前检查 `git diff --cached`；`.gitignore` 不会移除已被 Git 跟踪的敏感文件。

## 当前可接手内容

P0（交接必做）与 P1（用户可见的功能缺口）已全部完成，交易主线能跑通「拾物 → 到期草稿 → 审核上架 → 预约 → 取消/成交 → 归属异议 → 联系拾得者」完整闭环。每项的处理方式与回归守卫见 [`docs/team-handoff.md`](docs/team-handoff.md) 第 7 节。摘要：

- **部署**：`Dockerfile` / `Dockerfile.backend` / `docker-compose.yml` 齐备，但从未构建过镜像、未云端发布。这是唯一没被任何门禁覆盖的环节——本地跑的是 vite dev + uvicorn 直连，容器化路径一次都没走过。
- **模型**：真实权重未部署（`weights/` 为空，torch / ultralytics 未装），识别走降级逻辑——不报错，但也不做真识别。恢复需装 torch、下 CLIP 权重、核对分类映射与 YOLO-World 提示词。
- **前端扩展**：发布、匹配、消息、管理端、登录等页面尚未纳入 `e2e` 自动化，只有交易主线有守卫。动这些页面前建议先补冒烟用例，否则改坏了不会有人告诉你。
- **后端扩展**：按团队确定的范围维护认领与交易一致性。

以下明确不在首版范围，**不要顺手做**：交易专属聊天、在线支付、商品推荐、RepVGG + Triplet 检索重构、Uni-app 跨平台（理由见 `docs/roadmap_pending.md`）。

浏览器点击与视觉验收已由 `e2e/` 覆盖（3 条用例：市场只读、交易主线、期限入口只读），改动交易主线后请重跑，命令见 `docs/team-handoff.md` §6.2。

保留原开源版权与许可，README 和报告如实注明复用来源。
