# 校园失物招领与到期转售平台：前端说明

更新日期：2026-12-08。

本前端以原校园失物招领系统的 Vue 工程为基础，新增二手市场、我的交易和转售管理页面，复用原有登录、导航和界面风格。

核心业务是：**实际保管的拾物到期无人认领 → 自动生成交易草稿 → 管理员审核上架 → 买家预约 → 线下交付 → 确认完成，并保留拾物来源。**

当前版本是连接真实后端的课程演示 Demo，页面操作会写入数据库，不是静态页面或模拟接口。普通用户不能自由发布二手商品，商品来自符合条件的到期拾物。

## 1. 工程位置与技术栈

- 主工程：本仓库根目录（以下命令如未特别说明，均在仓库根目录执行）
- 前端目录：仓库根目录下的 `web`
- 技术栈：Vue 3、TypeScript、Vite、Vue Router、Pinia、Element Plus、Axios。
- 路由使用 Hash 模式，例如 `/#/market`。
- 后端：FastAPI，接口前缀为 `/api/v1`；当前本机演示使用 SQLite。

本机已验证的开发环境为 Node.js 22.20.0、npm 10.9.3。建议新环境使用相同版本或满足项目依赖要求的版本。

## 2. 本地启动

### 2.1 启动后端

在 PowerShell 中执行：

```powershell
# 在仓库根目录执行
$env:DEBUG = 'true'
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/run_backend.py --port 8000
```

以上命令适用于已经配置好的本机环境。新电脑需要先按 [后端说明](../docs/backend-integration.md) 准备虚拟环境、配置和数据库。

接口文档：http://127.0.0.1:8000/docs

### 2.2 启动前端

另开一个 PowerShell 终端：

```powershell
Set-Location web    # 从仓库根目录进入前端目录
npm.cmd run dev -- --host 127.0.0.1
```

访问：http://127.0.0.1:5175/#/market

本机依赖已经安装。仅首次安装或重新安装依赖时执行：

```powershell
npm config set cache "E:/CodexWork/cache/npm"   # 仅首次：缓存放到剩余空间充足的盘，也可换成任意本机目录
npm.cmd ci --no-audit --no-fund
```

前端固定使用 5175 端口；端口占用时会直接报错，不会自动切换端口。若服务已经运行，不必重复启动。终端启动的服务可用 `Ctrl+C` 停止。

### 2.3 接口与图片代理

`vite.config.ts` 中配置了以下开发代理：

| 请求路径 | 转发目标 |
|---|---|
| `/api` | `http://127.0.0.1:8000` |
| `/uploads` | `http://127.0.0.1:8000` |

默认请求地址为 `/api/v1`，本地开发不需要额外设置前端环境变量。代码支持 `VITE_API_BASE`；如果改成独立后端地址，需要同时检查后端跨域配置与图片访问地址，修改后重启 Vite。

## 3. 页面与已实现功能

| 页面 | 路由 | 功能与访问身份 |
|---|---|---|
| 登录 / 注册 | `/login` | 使用原账号系统登录 |
| 公示栏 | `/board` | 原失物、拾物浏览功能 |
| 发布 | `/publish` | 原发布与图片预识别入口 |
| 我的匹配 | `/matches` | 原候选匹配、认领相关功能 |
| 我的消息 | `/messages` | 原失物认领站内通信，不是交易聊天 |
| 我的发布 | `/mypublish` | 原本人发布记录 |
| 交接确认 | `/handover` | 原认领交接功能 |
| 管理后台 | `/admin` | 原管理功能，仅管理员 |
| 二手市场 | `/market` | 搜索在售商品、详情、来源、预约购买、提出归属异议 |
| 我的交易 | `/trade-orders` | 订单查询、取消、确认收货、拾物流转记录、本人异议进度 |
| 转售管理 | `/trade-admin` | 扫描到期拾物、编辑草稿、审核上架、拒绝、下架、处理归属异议；仅管理员 |

未登录访问业务页面会跳转登录。管理员导航根据用户角色显示，后端仍会独立验证权限。

## 4. 演示账号与体验顺序

本机演示账号及密码位于主工程的 `.local/trade-demo-accounts.json`，该文件不提交 Git。密码没有写入前端代码或本说明。

| 身份 | 登录学号 | 主要用途 |
|---|---|---|
| 买家 | `trade_demo_buyer` | 浏览、预约、取消、确认收货、提出异议 |
| 管理员 | `trade_demo_admin` | 审核商品和处理异议 |
| 拾得者 / 交付负责人 | `trade_demo_finder` | 查看拾物流转和待交付订单 |

输入账号文件中对应的密码，不支持任意账号密码登录。切换身份请退出后重新登录；同一浏览器配置下的窗口共享登录存储，多身份同时演示建议使用不同浏览器或不同浏览器配置。

已准备的虚构样例包括在售书包、在售耳机、待审雨伞、公示中的保温杯，图片为示意插图。它们的状态会随着演示操作改变。

建议按以下顺序体验：

1. 买家进入二手市场，打开书包或耳机，查看来源并预约购买。
2. 在我的交易查看订单，取消后商品恢复在售；实际演示交付后可确认完成。
3. 管理员进入转售管理，打开雨伞草稿，填写价格、交付负责人和处置依据，完成两项核查后审核上架。
4. 买家刷新市场，查看新上架的商品。
5. 拾得者进入我的交易中的拾物流转记录，查看公示、待审和交易阶段。
6. 如需展示异议流程，买家提交演示证据，由管理员核验；未成交商品会暂停交易。

刷新页面不会重置数据。初始化演示数据的方法见 [Demo 说明](../docs/frontend-demo.md)，展示脚本不会重置已经存在的记录。

## 5. 前端接口对接约定

接口封装集中在 `src/api`，交易相关封装为 `src/api/trade.ts`。下面路径均省略 `/api/v1` 前缀。

| 用途 | 方法与路径 |
|---|---|
| 商品列表 / 详情 | `GET /products`、`GET /products/{id}` |
| 预约下单 / 本人订单 | `POST /orders`、`GET /orders` |
| 取消 / 完成订单 | `POST /orders/{id}/cancel`、`POST /orders/{id}/complete` |
| 本人拾物流转历史 | `GET /users/me/found-items/history` |
| 提交归属异议 | `POST /products/{id}/ownership-reviews` |
| 本人异议列表 | `GET /users/me/ownership-reviews` |
| 扫描到期拾物 | `POST /admin/circulation/scan` |
| 管理商品列表 / 详情 | `GET /admin/products`、`GET /admin/products/{id}` |
| 保存草稿 | `PATCH /admin/products/{id}/draft` |
| 上架 / 拒绝 / 下架 | `POST /admin/products/{id}/approve`、`reject`、`remove` |
| 管理异议列表 | `GET /admin/ownership-reviews` |
| 异议判定 / 归还记录 | `POST /admin/ownership-reviews/{id}/resolve`、`confirm-return` |

对接注意事项：

- `src/api/request.ts` 自动附加 Bearer Token，交易接口返回的 `{code,message,data}` 会被解包为 `data`，页面无需重复读取 `response.data.data`。
- 图片使用 `fullImageUrl()` 处理，保留后端提供的签名参数；链接过期时重新获取记录。
- 草稿允许暂不填写价格，上架前必须补齐有效价格、负责人、处置依据等信息。是否能够上架由后端最终判断。
- 商品状态包括 `draft`、`on_sale`、`reserved`、`sold`、`removed`、`frozen`；订单状态包括 `pending`、`completed`、`canceled`。
- 商品和订单状态不能仅靠前端修改；接口拒绝操作时，应展示错误并刷新当前记录。
- 售出与归还是不同结果，来源拾物不会因售出被标记为归还。

完整参数、权限与错误规则见 [后端对接文档](../docs/backend-integration.md) 和 [OpenAPI](../docs/openapi.json)。

## 6. 模型如何衔接

原发布页调用 `POST /api/v1/vision/predict`，以 multipart 字段 `image` 上传图片。该接口直接返回 `category_id`、`label`、`confidence` 和可选 `categories`；请求封装兼容这种不带统一信封的返回格式。

后端保留了 YOLO / YOLO-World 推理服务、正式发布后的异步识别任务，以及 CLIP 候选匹配精排逻辑。接入真实模型主要发生在后端：安装依赖、放置权重、核对分类编号和提示词，并验证实际图片效果。保持接口契约时，前端无需直接加载模型。

当前真实权重和推理效果尚未部署验证，接口可响应不能视为模型识别成功。无模型时可以降级并人工填写。到期生成交易草稿会继承来源信息，不要求重新识别，也不会自动估价。

## 7. 已有接口与尚未完成内容

| 项目 | 后端状态 | 当前前端状态 |
|---|---|---|
| 商品草稿图片替换 | 已有 `POST /admin/products/{id}/images`，上传字段为 `images` | 未提供上传入口 |
| 公示期限调整 | 已有 `POST /admin/found-items/{id}/claim-deadline`，需截止时间与原因，受业务状态限制 | 未提供调整入口 |
| 交易专属聊天 | 未实现，原认领聊天不能直接当作交易聊天 | 未实现 |
| 在线支付 | 未实现，当前采用线下交付 | 未实现 |
| 真实模型部署 | 调用链存在，权重、依赖、分类映射和效果待验证 | 原识别入口保留 |
| 商品以图搜索 / 相似商品推荐 | 本次交易模块未实现 | 未实现 |

首版的验收重点是到期草稿、审核、订单、来源追溯和异议处理。真实支付不属于当前首版闭环要求。

## 8. 代码入口

```text
web/
├─ src/api/request.ts             请求封装与图片 URL
├─ src/api/trade.ts               交易接口与类型
├─ src/api/vision.ts              图片预识别调用
├─ src/router/index.ts            页面路由、导航与角色守卫
├─ src/stores/auth.ts             登录状态
├─ src/layouts/AppLayout.vue      公共布局
├─ src/views/MarketView.vue       二手市场
├─ src/views/TradeOrdersView.vue  我的交易
├─ src/views/TradeAdminView.vue   转售管理
├─ src/trade.css                 新增交易页面样式
├─ vite.config.ts                开发端口与代理
└─ package.json                  依赖与运行命令
```

## 9. 检查与构建

在 `web` 目录执行：

```powershell
npm.cmd run type-check
npm.cmd test
npm.cmd run build
```

构建产物位于 `web/dist`。生产环境需要单独配置 `/api` 和 `/uploads` 的反向代理，不能依赖 Vite 开发代理。工程已有 `nginx.conf`，其中后端地址为 `backend:8000`，部署时需要与实际服务名称和网络一致。

截至上述更新日期，类型检查、生产构建、现有 8 项前端测试已通过；通过 Vite 代理实际验证了登录、签名图片、搜索、草稿保存、权限隔离、预约与取消、流转历史及异议查询。

浏览器自动化验收已补齐：用 Playwright 驱动系统已安装的 Edge（headless），在**独立验收栈**（前端 5176 / 后端 8001 / 独立库 `dev.e2e.db`，并关闭后台到期扫描与接口限流）上跑通「买家市场 → 预约 → 取消 → 管理员扫描到期拾物 → 审核上架 → 市场可见 → 拾物流转 → 归属异议 → 认定归属成立」整条主线，另有两项只读用例覆盖市场列表与详情、到期转售拾物与期限调整入口；**共 3 条用例通过**。脚本与截图位于 `e2e/`（已入库），操作见 `docs/frontend-demo.md` 的「本地浏览器验收」。注意 3 条用例有顺序依赖，且必须 `--workers=1` 串行跑。

## 10. 常见问题

| 现象 | 检查方向 |
|---|---|
| 页面无法打开 | 确认 Vite 已运行，使用 5175 端口 |
| 页面能打开，但登录或商品加载失败 | 检查 8000 端口后端和 Vite 代理目标 |
| 登录失败 | 使用账号文件中的真实演示密码，检查后端错误信息 |
| 看不到转售管理 | 当前账号必须是管理员 |
| 草稿没有出现在市场 | 草稿默认私有，审核上架后才进入市场列表 |
| 图片不显示 | 检查 `/uploads` 代理；重新获取记录以更新签名链接 |
| 扫描没有生成新草稿 | 可能未到期、未保管、正在认领、存在异议或已经生成过商品；不是每次扫描都会新增 |
| 模型没有给出有效识别结果 | 当前真实模型尚未完成部署验证，先使用人工纠正 |

复用来源与许可见 [第三方说明](../docs/third-party-notices.md)。
