# API 文档

本文整理 DataCraft 当前后端 API。所有业务 API 默认前缀为 `/api/v1`，健康检查 `/health` 除外。

## 通用约定

### 响应信封

成功响应统一格式：

```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

分页响应统一放在 `data` 内：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [],
    "total": 0,
    "page": 1,
    "page_size": 20
  }
}
```

失败响应统一格式：

```json
{
  "code": 42201,
  "message": "指标配置语义非法",
  "data": null
}
```

### 常见错误码

| 错误码 | HTTP 状态 | 说明 |
| --- | --- | --- |
| `40001` | 400/422 | 请求参数非法或大模型调用参数异常。 |
| `40401` | 404 | 资源不存在。 |
| `40901` | 409 | 指标名称重复。 |
| `40902` | 409 | 指标已被任务引用，禁止删除。 |
| `42201` | 422 | 指标配置语义非法，例如字段不在白名单、操作符不支持。 |
| `42202` | 422 | 指标已停用，无法执行。 |
| `50001` | 500 | 内部错误。 |

## 数据结构

### FilterItem

```json
{
  "field": "status",
  "op": "eq",
  "value": "approved"
}
```

### MeasureItem

```json
{
  "aggregation": "avg",
  "field": "duration_seconds"
}
```

`aggregation` 支持：

- `count`
- `sum`
- `avg`
- `max`
- `min`

`count(*)` 使用：

```json
{
  "aggregation": "count",
  "field": null
}
```

### OrderItem

```json
{
  "field": "count",
  "dir": "desc"
}
```

`dir` 支持 `asc`、`desc`。

### RunResult

同步查询和任务结果统一使用以下结构：

```json
{
  "columns": ["status", "count"],
  "rows": [
    ["approved", 120],
    ["pending", 30]
  ],
  "total_rows": 2
}
```

## 健康检查

### GET /health

检查服务是否启动。

响应示例：

```json
{
  "status": "ok"
}
```

## 指标配置 API

### POST /api/v1/metrics

创建指标配置。

请求体：

```json
{
  "name": "各审核状态素材数量",
  "description": "审核数据概览",
  "source_dataset": "assets",
  "measures": [
    { "aggregation": "count", "field": null }
  ],
  "dimensions": ["status"],
  "filters": [],
  "order_by": [
    { "field": "count", "dir": "desc" }
  ]
}
```

响应 `data`：

```json
{
  "id": 1,
  "name": "各审核状态素材数量",
  "description": "审核数据概览",
  "source_dataset": "assets",
  "measures": [
    { "aggregation": "count", "field": null }
  ],
  "dimensions": ["status"],
  "filters": [],
  "order_by": [
    { "field": "count", "dir": "desc" }
  ],
  "enabled": true
}
```

说明：

- 创建前会校验字段、度量、筛选、排序是否合法。
- 指标名称必须唯一。

### GET /api/v1/metrics

分页查询指标配置列表。

查询参数：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `enabled` | boolean | 否 | 无 | 按启用状态过滤。 |
| `keyword` | string | 否 | 无 | 按名称或描述模糊搜索。 |
| `page` | integer | 否 | `1` | 页码，从 1 开始。 |
| `page_size` | integer | 否 | `20` | 每页数量，最大 100。 |
| `sort` | string | 否 | `created_at:desc` | 排序，支持 `created_at`、`updated_at`、`name`。 |

示例：

```bash
curl "http://localhost:8000/api/v1/metrics?page=1&page_size=20&enabled=true"
```

响应 `data`：

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 20
}
```

### PUT /api/v1/metrics/{metric_id}

更新指标配置。

请求体与创建指标一致。

说明：

- 更新是完整替换指标配置字段。
- 会重新校验配置合法性。
- 重名检查会排除当前指标自身。

### PATCH /api/v1/metrics/{metric_id}/status

启用或停用指标。

请求体：

```json
{
  "enabled": false
}
```

说明：

- 停用指标不能通过同步执行接口执行。
- 历史任务和历史结果不受影响。

### DELETE /api/v1/metrics/{metric_id}

删除指标配置。

说明：

- 如果指标已被 `query_tasks` 引用，会返回 `40902`。
- 已产生任务的指标建议改用停用。

### POST /api/v1/metrics/{metric_id}/run

同步执行指标查询。

请求体：

```json
{
  "extra_filters": [
    { "field": "city", "op": "eq", "value": "上海" }
  ]
}
```

响应 `data`：

```json
{
  "columns": ["status", "count"],
  "rows": [
    ["approved", 10],
    ["pending", 3]
  ],
  "total_rows": 2
}
```

说明：

- `extra_filters` 只参与本次执行，不会写回指标配置。
- 停用指标会返回 `42202`。
- 查询 SQL 由统一 `query_builder` 生成。

## 任务 API

### POST /api/v1/tasks

创建普通指标查询任务。

请求体：

```json
{
  "metric_config_id": 1,
  "task_type": "query",
  "params": {
    "extra_filters": [
      { "field": "status", "op": "eq", "value": "approved" }
    ]
  }
}
```

响应 `data`：

```json
{
  "id": 1,
  "task_type": "query",
  "metric_config_id": 1,
  "task_name": null,
  "status": "pending",
  "result": null,
  "error_message": null,
  "retry_count": 0,
  "max_retries": 3,
  "started_at": null,
  "finished_at": null,
  "created_at": "2026-06-14T10:00:00Z"
}
```

说明：

- 创建后状态为 `pending`。
- 后台 worker 会轮询并执行任务。

### GET /api/v1/tasks

分页查询任务列表。

查询参数：

| 参数 | 类型 | 必填 | 默认值 | 说明 |
| --- | --- | --- | --- | --- |
| `status` | string | 否 | 无 | 按任务状态过滤。 |
| `metric_config_id` | integer | 否 | 无 | 按指标 ID 过滤。 |
| `page` | integer | 否 | `1` | 页码。 |
| `page_size` | integer | 否 | `20` | 每页数量，最大 100。 |

`status` 支持：

- `pending`
- `running`
- `success`
- `failed`

响应 `data`：

```json
{
  "items": [],
  "total": 0,
  "page": 1,
  "page_size": 20
}
```

### GET /api/v1/tasks/{task_id}

查询单个任务详情。

响应 `data`：

```json
{
  "id": 1,
  "task_type": "query",
  "metric_config_id": 1,
  "task_name": null,
  "status": "success",
  "result": {
    "columns": ["status", "count"],
    "rows": [["approved", 120]],
    "total_rows": 1
  },
  "error_message": null,
  "retry_count": 0,
  "max_retries": 3,
  "started_at": "2026-06-14T10:00:01Z",
  "finished_at": "2026-06-14T10:00:02Z",
  "created_at": "2026-06-14T10:00:00Z"
}
```

### POST /api/v1/tasks/{task_id}/retry

重试失败任务。

说明：

- 只有 `failed` 状态任务可以重试。
- 重试会将任务状态重置为 `pending`，清空错误信息和重试次数。

## 数据集 API

### GET /api/v1/datasets/{dataset}/facets

返回数据集可枚举字段的去重值，用于前端筛选下拉框。

示例：

```bash
curl "http://localhost:8000/api/v1/datasets/assets/facets"
```

响应 `data`：

```json
{
  "status": ["approved", "pending", "rejected"],
  "uploader": ["张三", "李四"],
  "city": ["上海", "北京"],
  "platform": ["抖音", "快手"],
  "tags": ["活动", "短视频"]
}
```

说明：

- 只返回字段注册表中可作为维度且类型为字符串或数组的字段。
- 数组字段会先展开再去重。

## AI API

### GET /api/v1/ai/mcp

返回轻量 MCP 风格工具说明，供大模型了解可用工具、数据集和规则。

响应 `data` 结构：

```json
{
  "tools": [
    {
      "name": "submit_sql_query_task",
      "description": "根据用户数据需求提交只读 SQL 查询任务。工具只返回任务 ID，查询结果到任务列表查看。",
      "input_schema": {},
      "output_schema": {}
    }
  ],
  "datasets": {},
  "rules": []
}
```

说明：

- 这个接口只描述工具能力，不执行查询。

### POST /api/v1/ai/mcp/submit-sql-query-task

提交 AI SQL 查询任务。

请求体：

```json
{
  "requirement": "统计各审核状态素材数量",
  "sql": "SELECT status, count(*) AS value FROM assets GROUP BY status"
}
```

响应 `data`：

```json
{
  "id": 2,
  "task_type": "ai_sql",
  "metric_config_id": null,
  "task_name": "统计各审核状态素材数量",
  "status": "pending",
  "result": null,
  "error_message": null,
  "retry_count": 0,
  "max_retries": 3,
  "started_at": null,
  "finished_at": null,
  "created_at": "2026-06-14T10:00:00Z"
}
```

说明：

- SQL 会经过 `normalize_ai_sql` 校验。
- 只允许单条 `SELECT` 或 `WITH` 查询。
- 不允许写操作、高危函数或多语句。
- 查询结果由 worker 写入任务结果，前端在任务列表查看。

### POST /api/v1/ai/chat

面向前端 AI 聊天框的入口。后端调用配置的大模型，让模型判断需求是追问、拒绝，还是生成 SQL 并创建任务。

请求体：

```json
{
  "messages": [
    {
      "role": "user",
      "content": "统计各城市已通过素材的平均视频时长"
    }
  ]
}
```

响应 `data`，追问示例：

```json
{
  "action": "ask",
  "message": "请确认要查询的时间范围。",
  "task": null
}
```

响应 `data`，拒绝示例：

```json
{
  "action": "reject",
  "message": "当前数据结构没有点赞数字段，无法查询点赞数。",
  "task": null
}
```

响应 `data`，提交任务示例：

```json
{
  "action": "submit",
  "message": "可以查询，已为你提交后台任务。",
  "task": {
    "id": 3,
    "task_type": "ai_sql",
    "metric_config_id": null,
    "task_name": "按城市统计已通过素材的平均视频时长",
    "status": "pending",
    "result": null,
    "error_message": null,
    "retry_count": 0,
    "max_retries": 3,
    "started_at": null,
    "finished_at": null,
    "created_at": "2026-06-14T10:00:00Z"
  }
}
```

说明：

- `messages` 最少 1 条，最多 20 条。
- 单条消息 `content` 最长 4000 字。
- 如果模型返回 `submit`，后端会创建 `ai_sql` 任务。
- 任务名称优先使用模型返回的 `summary`，否则使用用户需求。

## 字段能力参考

配置化指标的字段能力由 `app/registry.py` 控制。

### 可分组维度

- `status`
- `uploader`
- `city`
- `platform`
- `tags`

### 可筛选字段

| 字段 | 操作符 |
| --- | --- |
| `status` | `eq`、`neq`、`in` |
| `uploader` | `eq`、`in` |
| `city` | `eq`、`in` |
| `platform` | `eq`、`in` |
| `file_size_bytes` | `eq`、`gt`、`gte`、`lt`、`lte` |
| `duration_seconds` | `gt`、`gte`、`lt`、`lte`、`between` |
| `uploaded_at` | `gte`、`lte`、`between` |
| `tags` | `contains_any`、`contains_all` |

### 可聚合字段

- `count(*)`
- `file_size_bytes`
- `duration_seconds`

可聚合字段支持 `sum`、`avg`、`max`、`min`；`count` 可以用于 `count(*)`。

## 调用示例

### 创建指标并同步执行

```bash
curl -X POST "http://localhost:8000/api/v1/metrics" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "各审核状态素材数量",
    "source_dataset": "assets",
    "measures": [{"aggregation": "count", "field": null}],
    "dimensions": ["status"],
    "filters": [],
    "order_by": [{"field": "count", "dir": "desc"}]
  }'
```

```bash
curl -X POST "http://localhost:8000/api/v1/metrics/1/run" \
  -H "Content-Type: application/json" \
  -d '{"extra_filters":[]}'
```

### 创建异步任务并查看结果

```bash
curl -X POST "http://localhost:8000/api/v1/tasks" \
  -H "Content-Type: application/json" \
  -d '{"metric_config_id":1,"task_type":"query","params":{}}'
```

```bash
curl "http://localhost:8000/api/v1/tasks/1"
```

### AI 聊天提交任务

```bash
curl -X POST "http://localhost:8000/api/v1/ai/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "messages": [
      {"role": "user", "content": "统计各审核状态素材数量"}
    ]
  }'
```
