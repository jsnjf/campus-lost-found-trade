#!/usr/bin/env bash
# 为浏览器验收准备一套**独立**演示库（dev.e2e.db），与日常开发库 dev.db 完全隔离。
#
# 为什么要独立库：
#   1) 后端 CirculationWorker 在启动 1 秒后就会扫描"到期拾物"并自动创建
#      「待审核」草稿（app/services/circulation_service.py 的 create_draft），
#      共享库时"待审核"列表会在跑测过程中凭空变化，断言必然漂移；
#   2) 人工在 Edge 里点演示站点会真实下单/审核，与自动化抢同一件商品。
# 因此验收栈固定为：后端 8001 + 前端 5176 + dev.e2e.db + 关闭后台 worker 与限流。
set -euo pipefail
# 从脚本位置回到仓库根（e2e/ → 仓库根），不写死本机绝对路径
cd "$(dirname "$0")/.."

export DATABASE_URL="sqlite:///./dev.e2e.db"
export DEBUG=true
export PYTHONUTF8=1

./.venv/Scripts/python.exe - <<'PY'
import os
for f in ('dev.e2e.db', 'dev.e2e.db-wal', 'dev.e2e.db-shm'):
    if os.path.exists(f):
        os.remove(f)
        print('removed', f)
PY

./.venv/Scripts/python.exe scripts/run_backend.py --prepare-only >/dev/null
./.venv/Scripts/python.exe scripts/seed_trade_demo.py >/dev/null
./.venv/Scripts/python.exe scripts/seed_trade_showcase.py >/dev/null

./.venv/Scripts/python.exe - <<'PY'
import sqlite3
db = sqlite3.connect('dev.e2e.db')
print('products:', db.execute('select id,title,status from products').fetchall())
print('orders:', db.execute('select count(*) from orders').fetchone()[0],
      'reviews:', db.execute('select count(*) from ownership_reviews').fetchone()[0])
PY
echo "OK: dev.e2e.db 已就绪"
