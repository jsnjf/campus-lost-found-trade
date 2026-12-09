#!/usr/bin/env bash
# 本地验收前置：把演示库复位到初始状态（2 件在售 / 1 件待审 / 1 件公示中）。
# 用法：先停掉占用 8000 的后端，再执行本脚本；随后自行启动后端并运行 playwright。
set -euo pipefail
# 从脚本位置回到仓库根（e2e/ → 仓库根），不写死本机绝对路径
cd "$(dirname "$0")/.."

if netstat -ano 2>/dev/null | grep -qE ":8000\s+.*LISTENING"; then
  echo "端口 8000 仍被占用，请先停止后端" >&2
  exit 1
fi

./.venv/Scripts/python.exe - <<'PY'
import os
for f in ('dev.db', 'dev.db-wal', 'dev.db-shm'):
    if os.path.exists(f):
        os.remove(f)
        print('removed', f)
PY

DEBUG=true PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/run_backend.py --prepare-only >/dev/null
DEBUG=true PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/seed_trade_demo.py >/dev/null
DEBUG=true PYTHONUTF8=1 ./.venv/Scripts/python.exe scripts/seed_trade_showcase.py >/dev/null

./.venv/Scripts/python.exe - <<'PY'
import sqlite3
db = sqlite3.connect('dev.db')
print('products:', db.execute('select id,title,status from products').fetchall())
print('orders:', db.execute('select count(*) from orders').fetchone()[0],
      'reviews:', db.execute('select count(*) from ownership_reviews').fetchone()[0])
PY
