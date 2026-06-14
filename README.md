# 指标配置后台服务

面向业务人员的指标配置后台：通过配置定义指标（聚合 / 分组 / 筛选 / 排序），由统一查询引擎安全生成并执行 SQL，支持异步任务执行，并配套 Vue 轻量管理界面。

## 技术栈

- **后端**：Python 3.10 · FastAPI · SQLAlchemy 2.0 · PostgreSQL · Alembic · 进程内任务队列
- **前端**：Vue 3 · Naive UI · Vite · ECharts · Axios

## 方式一：本地运行

前置：Python 3.10+、本机 PostgreSQL。先建运行库：

```bash
createdb datacraft
```

> 测试库 `datacraft_test` 无需手工创建，`pytest` 启动时会自动建库

启动后端：

```bash
pip install -r requirements.txt
cp .env.example .env     # 按需改 DATABASE_URL
alembic upgrade head     # 建表 + 索引
python -m app.seed       # 灌预置指标
python run.py            # 启动后端，默认 127.0.0.1:8000（可用 HOST/PORT/RELOAD 覆盖）
```

`/docs` 查看交互式 API 文档。

启动前端：

```bash
cd web
yarn install
yarn dev
```

打开 http://localhost:3000。Vite 将 `/api` 代理到后端 8000 端口。页面包括：指标配置（增删改启停）、执行查询（表格 + 柱状图）、AI 执行、任务列表（状态筛选 + 自动轮询）。

## 方式二：Docker 运行

只需 Docker，无需本机 Python / Node / PostgreSQL：

```bash
cp .env.docker.example .env   # 按需填 LLM_API_KEY（可留空）
docker compose up             # 首次自动建表 + 灌种子数据
```

打开 http://localhost:8080 即可使用全部功能，`/docs` 同样可访问。

- **自带数据库**：默认起一个 PostgreSQL 容器，数据存命名 volume，重启不丢；端口不映射宿主机，不与本机已有 PostgreSQL 冲突。
- **改用自己的库**：编辑 `.env`，置空 `COMPOSE_PROFILES` 并将 `DATABASE_URL` 指向自己的库（容器访问宿主机用 `host.docker.internal`）。
- **种子数据**：`.env` 里改 `SEED_ON_START` / `SEED_ASSETS`。
- **端口**：`.env` 里改 `WEB_PORT`（默认 8080）。

## AI 执行 / MCP

`/api/v1/ai/mcp` 暴露给大模型的 MCP 风格工具说明，`POST /api/v1/ai/chat` 提供面向用户的 AI 聊天入口。用户只输入数据需求；大模型先依据现有 `assets` 字段判断是否可完成，不支持或不明确时提示 / 追问，可完成时在后台生成只读 SQL 并创建任务。

前端「AI 执行」页为聊天框形式，默认使用后端配置的 DeepSeek 模型。接口只返回 AI 回复与任务信息，不返回查询结果；worker 执行后结果写入任务表，在「任务列表」查看。AI SQL 仅允许单条 `SELECT` / `WITH` 查询。

## 测试

```bash
pytest -v
```

## 示例请求

```bash
# 执行「各审核状态素材数量」
curl -XPOST localhost:8000/api/v1/metrics/1/run -H 'Content-Type: application/json' -d '{}'

# 创建异步任务并查状态
curl -XPOST localhost:8000/api/v1/tasks -H 'Content-Type: application/json' \
  -d '{"metric_config_id":1,"task_type":"query"}'
curl localhost:8000/api/v1/tasks/1
```
