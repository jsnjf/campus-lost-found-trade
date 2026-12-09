# 校园失物招领与到期转售后端

以失物招领为主工程，补齐「到期无人认领 → 自动草稿 → 管理员审核 → 线下交易 → 来源追溯」。

- [启动、演示、接口与部署说明](docs/backend-integration.md)
- [开发与验证进度](docs/implementation-progress.md)
- [前端 Demo 体验与启动](docs/frontend-demo.md)
- [完整 OpenAPI](docs/openapi.json)
- [复用来源与许可](docs/third-party-notices.md)

```powershell
# 已进入仓库根目录（克隆后 cd 到该目录即可）
$env:DEBUG = 'true'
$env:PYTHONUTF8 = '1'
.venv\Scripts\python.exe scripts/run_backend.py
```

Swagger 地址：`http://127.0.0.1:8000/docs`。原 Vue 前端已接入二手市场、我的交易和管理员转售审核 Demo，地址为 `http://127.0.0.1:5175/#/market`。真实模型权重尚需对接。
