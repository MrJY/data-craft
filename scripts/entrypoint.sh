#!/usr/bin/env bash
# 容器启动：等数据库就绪 → 跑迁移 → （可选）灌种子 → 起 uvicorn（含进程内 worker）
set -euo pipefail

echo "[entrypoint] 等待数据库就绪..."
python - <<'PY'
import os
import sys
import time

import psycopg2

# SQLAlchemy 的 +psycopg2 方言前缀 psycopg2 不认，去掉
url = os.environ["DATABASE_URL"].replace("postgresql+psycopg2://", "postgresql://")
deadline = time.time() + 60
last_err = None
while time.time() < deadline:
    try:
        psycopg2.connect(url).close()
        print("[entrypoint] 数据库已就绪")
        sys.exit(0)
    except Exception as exc:  # noqa: BLE001
        last_err = exc
        time.sleep(1)
print(f"[entrypoint] 60s 内无法连接数据库，请检查 DATABASE_URL：{last_err}", file=sys.stderr)
sys.exit(1)
PY

echo "[entrypoint] 执行数据库迁移..."
alembic upgrade head

if [ "${SEED_ON_START:-true}" = "true" ]; then
  echo "[entrypoint] 灌入种子数据（SEED_ASSETS=${SEED_ASSETS:-2000}）..."
  python -m app.seed
fi

echo "[entrypoint] 启动 uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
