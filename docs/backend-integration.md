# 到期拾物转售：后端交付与前端对接

仓库位置：本仓库根目录（后端 `app`、前端 `web` 均在其下，命令默认从仓库根目录执行）。原失物招领前端已接入市场、订单、审核和异议 Demo，见 [前端体验说明](frontend-demo.md)。本文件保留完整后端接口约定，供后续完善页面使用。

## 1. 当前业务范围

实际保管的拾物完成公示、到期无人认领后，后台扫描生成唯一私有草稿。管理员核实保管、处置依据和公开内容，填写价格、卖家后上架。买家下单占用物品，线下交付后由买家确认完成。成交保留原拾物、图片和订单，不把成交误记为归还。

首版不开放普通用户自由发商品，不接在线支付，不迁入二手项目的独立账号体系。商品推荐、收藏、交易专用即时聊天另行开发。原站内信继续服务失物招领，不能将商品 ID 当作 found_id。

## 2. 本地启动

依赖、缓存和数据均建议放 E 盘。在 PowerShell 中执行：

```powershell
# 已进入仓库根目录（克隆后 cd 到该目录即可）
$env:DEBUG = 'true'
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/run_backend.py
```

启动器首次根据 `.env.backend.example` 生成 `.env` 和随机 JWT 密钥；已有配置不覆盖。每次启动先执行 Alembic 迁移，再以一个应用进程启动服务。

- Swagger：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`
- 完整接口定义：`http://127.0.0.1:8000/openapi.json`
- 可导入前端工具的导出文件：`docs/openapi.json`

系统环境存在 `DEBUG=release` 时会覆盖 `.env` 的布尔配置，因此上述命令显式指定 `DEBUG=true`。正式部署使用 `DEBUG=false`。

其他机器安装轻量环境：创建 Python 3.12 虚拟环境后，`python -m pip install -r requirements-backend.lock`（精确版本）。`requirements-backend.txt` 是范围约束的源文件，仅在升级依赖时修改，装环境不要直接用它。该依赖集合不安装 torch、ultralytics 或模型权重；无模型时原识别服务降级，人工分类和交易流程仍可用。

## 3. 演示与管理员账号

```powershell
.venv\Scripts\python.exe scripts/run_backend.py --prepare-only
.venv\Scripts\python.exe scripts/seed_trade_demo.py
```

脚本仅支持本地 SQLite，创建三个独立账号和一个虚构的已到期拾物；不修改已有用户和真实物品。随机密码保存在 `.local/trade-demo-accounts.json`，该文件不进入 Git。重复运行不会重置密码，也不会重复造数据。

另开终端启动服务，然后运行：

```powershell
.venv\Scripts\python.exe scripts/smoke_trade.py
```

这会通过真实 HTTP 登录演示管理员、拾得者和买家，审核演示商品并完成成交。希望手动演示时先不运行此脚本，直接在 Swagger 中逐步操作；登录 `/api/v1/auth/login`，将返回的 access_token 填入 Authorize。

正式环境管理员沿用原 `scripts/seed.py` 的创建入口，配置自己的学号、手机号和密码。生产不要启用 `DEMO_MODE`、`SHOW_SMS_CODE` 或使用演示数据。

## 4. 统一接口规则

- 基础路径 `/api/v1`，沿用原 JWT：`Authorization: Bearer <access_token>`。
- 成功 HTTP 200，响应 `{ "code": 0, "message": "success", "data": ... }`；前端同时检查 HTTP 状态及 code。
- 列表 `data={items,total,page,page_size}`，页大小默认 20、上限 100。
- 金额使用 Decimal，JSON 输出字符串，例如 `"25.00"`；不要用浮点累加计算金额。
- 数据库时间为 UTC；响应中无时区后缀的时间也按 UTC 解释。修改截止时间必须传含时区的 ISO 8601，例如 `2027-06-01T00:00:00Z`。
- 图片响应为签名 URL，过期后重新获取详情。编辑草稿时提交原始 `/uploads/文件名`，不能提交带查询参数的签名 URL；换图优先用商品图片上传接口。
- 未认证 401、无权限 403、不可公开或不存在 404、业务冲突 409（新增 code=8001）、参数错误 422、频率限制 429。
- `eligible` 专指“现在能否新建草稿”，已有商品必为 false；已有草稿能否上架由审核接口重新核验，不能据 eligible 隐藏审核按钮。

## 5. 接口清单

下表均省略 `/api/v1`。`管理员`指主工程 `user.role=1`，普通用户不能调用管理接口。

| 方法与路径 | 权限 | 用途 |
|---|---|---|
| GET `/found-items/{id}/circulation` | 拾得者/管理员 | 公示时间、截止时间、阶段、商品 ID、阻塞原因 |
| GET `/users/me/found-items/history` | 登录用户 | 本人的历史拾物，包含到期、撤回及后续流转 |
| GET `/admin/circulation/candidates` | 管理员 | 所有到期记录及原因，包含已转售记录 |
| POST `/admin/circulation/scan` | 管理员 | 手动补扫描，与后台任务相同规则 |
| POST `/admin/found-items/{id}/claim-deadline` | 管理员 | 延长期限或为历史记录重新开启公示 |
| GET `/admin/products?status=draft` | 管理员 | 草稿及商品分页，status 可不传 |
| GET `/admin/products/{id}` | 管理员 | 包含来源快照、审核及处置依据的详情 |
| PATCH `/admin/products/{id}/draft` | 管理员 | 编辑待审草稿 |
| POST `/admin/products/{id}/images` | 管理员 | multipart，images 为 1～9 张图片，替换草稿图片 |
| POST `/admin/products/{id}/approve` | 管理员 | 确认信息完整后上架 |
| POST `/admin/products/{id}/reject` | 管理员 | 拒绝草稿，记录原因，不再重复生成 |
| POST `/admin/products/{id}/remove` | 管理员 | 下架在售或预订商品，同时取消待完成订单 |
| GET `/products?keyword=&category=` | 登录用户 | 只列在售商品 |
| GET `/products/{id}` | 登录用户 | 已公开商品详情，可展示预订、冻结、成交状态 |
| POST `/orders` | 登录用户 | 下单，body 只有 product_id |
| GET `/orders?role=buyer` | 登录用户 | 本人订单；role 支持 all/buyer/seller |
| GET `/orders/{id}` | 买卖双方 | 订单详情 |
| POST `/orders/{id}/cancel` | 买卖双方 | 取消待完成订单，重复取消幂等 |
| POST `/orders/{id}/complete` | 买家 | 确认线下交付，重复完成幂等 |
| GET `/admin/orders` | 管理员 | 分页查看全部订单 |
| POST `/products/{id}/ownership-reviews` | 登录用户 | 提交归属异议并冻结未成交商品 |
| GET `/users/me/ownership-reviews` | 登录用户 | 查看本人的异议和结果 |
| GET `/admin/ownership-reviews?status=pending` | 管理员 | 处理异议列表 |
| POST `/admin/ownership-reviews/{id}/resolve` | 管理员 | 审核异议成立或驳回 |
| POST `/admin/ownership-reviews/{id}/confirm-return` | 管理员 | 未成交、异议成立并完成核实交接后记录归还 |

未上架草稿和下架商品不对普通用户开放商品详情；自己的来源仍可在历史中查看。

## 6. 请求示例

编辑草稿：

```json
{
  "title": "蓝色书包",
  "description": "可公开的成色及交接说明",
  "price": "25.00",
  "seller_id": 2,
  "disposal_basis": "管理员核实的处置依据或授权编号"
}
```

卖家由管理员指定，可为实际负责交易的保管账号，不自动把拾得者当作所有权人。上架请求必须为：

```json
{"custody_confirmed": true, "public_content_confirmed": true}
```

拒绝、下架、确认归还：`{"reason":"具体原因或交接记录"}`。

修改期限：`{"claim_deadline_at":"2027-06-01T00:00:00Z","reason":"延长公示"}`。

归属异议：`{"evidence":"至少十个字符的证据说明，说明独有特征和可提供凭证"}`。

处理异议：`{"decision":"upheld","reason":"核验通过"}`，或 decision=`rejected`。

前端处理 409 时展示 message，并刷新商品、订单或认领状态，不重复提交已失效操作。

## 7. 状态与异常分支

| 对象 | 状态及前端含义 |
|---|---|
| Product | draft 待审；on_sale 在售；reserved 已被订单占用；sold 已售；removed 拒绝/下架；frozen 归属核验中 |
| Order | pending 待线下完成；completed 已完成；canceled 已取消 |
| OwnershipReview | pending 待核验；rejected 驳回；upheld 成立待处理；returned 已归还 |
| Circulation 无商品时 | claiming 公示/认领阶段；returned 已归还。是否到期看 deadline 与 reasons，不只看 stage |

- 草稿阶段仍允许认领；真实认领中的状态 1、4 阻止审核。自动候选状态 0 不阻止转售。
- 从未上架的草稿被拒绝后仍可按原流程认领；来源唯一约束仍阻止再次生成商品。
- 已上架商品退出普通匹配、认领、旧交接和新建失物站内信入口。归属问题通过异议处理。
- 下单只预订，买家确认完成才成交。买卖双方可以取消，第三人不能操作，完成/取消终态不能互相转换。
- 异议冻结期间不能购买或完成订单；取消订单不会解除冻结。
- 多个异议必须全部处理；最后一个异议驳回后，根据有无有效订单恢复预订或在售。
- 异议成立：取消待完成订单、下架，管理员在没有其他未结异议时确认归还。
- 已成交后仍可记录异议及处理结果，但不自动改写成交和归还记录，需人工处理后续问题。

阻塞原因：`deadline_not_set` 未开启公示；`not_due` 未到期；`deleted` 已撤回；`resolved` 已归还；`not_in_custody` 未保管；`excluded_category` 不支持普通转售的类别；`claim_in_progress` 正在认领；`already_converted` 已关联商品；`ownership_review_pending` 存在未结异议。

## 8. 期限、迁移与后台任务

`CLAIM_PERIOD_DAYS` 默认 90，仅为可配置演示业务参数，不代表处置授权。新记录按服务端发布时间计算截止日期，拾获时间不能缩短公示。管理员只能延长；配置修改不追溯修改存量记录。公示超过原 90 天时，记录可见期限同步保证覆盖公示期。

迁移 `0011_circulation` 在原 head `0010_recognition_task` 后增加两个可空时间列及三张交易表。历史记录保持 NULL，绝不会因旧 expires_at 已过期直接变商品；管理员启用历史记录时，必须重新安排完整配置公示期。生产升级先备份，再执行 `alembic -c migrations/alembic.ini upgrade head`，仅 create_all 不会补旧表列。降级会删除三张交易表，不用于日常回退。

扫描默认每 300 秒执行；每批 100 条，使用游标继续扫本轮全部到期记录，每条独立事务，重启会补扫。相同来源有唯一约束，重复扫描不重复建商品。单条失败记录日志，其余继续处理；`skipped` 为原因计数，同一条可以有多个原因。

订单使用来源拾物→商品→订单的锁定顺序，MySQL 通过 FOR UPDATE 串行处理同一来源；活跃订单 product_id 唯一约束作为额外保障。SQLite 用写锁支持本地演示，不能替代 MySQL 的验收结果。

清理任务保留所有启用转售公示的拾物，以及关联商品的来源、匹配和站内信。商品图和原始快照图都加入图片引用检查。此版本采用保守留存，暂未实现成交多年后的归档删除规则。

## 9. AI 接口衔接

保留原 `/api/v1/vision/predict`、异步 recognition_task 和既有结果结构。商品草稿复制来源图片、标签、外观信息，不重新调用模型，也不让 AI 自动估价。模型不可用时，管理员仍可人工填写并上架。

`.env.backend.example` 将通用检测文件配置为 `yolov8n.pt`，但当前轻量环境未安装真实推理依赖及权重。模型负责人需安装对应依赖、放置权重、核对类别映射；YOLO-World 还需分类表中 recognition_mode=1 和有效 yolo_prompt 才会激活。通用 COCO 类别不覆盖所有校园物品，不能仅换文件名就声称完成识别验证。CLIP 沿用原扩展入口，真实效果另测。

## 10. 部署与验证

轻量部署文件：`Dockerfile.backend`、`compose.backend.yml`，包含 MySQL 和后端。配置 `.env` 中 MYSQL_ROOT_PASSWORD、MYSQL_PASSWORD、JWT_SECRET 后执行 `docker compose -f compose.backend.yml up -d --build`。数据库口令用于 URL 时需编码，演示可使用随机字母数字口令。容器端口默认只绑定本机，公网部署另配反向代理与 HTTPS。

原 Dockerfile 保留供模型成员参考；本次后端应使用轻量文件，它不安装模型。Docker 数据目录由宿主机 Docker 设置决定，Windows 上首次拉镜像前检查磁盘位置；本次没有替用户迁移 Docker 数据目录。

```powershell
$env:TEMP = Join-Path $PWD '.tmp'   # 任意有剩余空间的本地目录
$env:TMP = $env:TEMP
.venv\Scripts\python.exe -m pytest -q --disable-warnings
```

真实 MySQL 的专用验证：设置 `TRADE_MYSQL_SERVER_URL` 为有建库权限的本地测试实例连接串，再运行 `python -m pytest tests/test_circulation_mysql.py -q`。测试自动新建随机 `trade_test_*` 数据库，结束只删除该随机库，不使用业务数据库。验证迁移往返、两个买家并发、认领与上架竞争、两个扫描器幂等。没有该环境变量时明确 skip。

实际验证记录见 `docs/implementation-progress.md`。
