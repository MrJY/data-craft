# AI 查询

本文说明 DataCraft 的 AI 查询能力：用户用自然语言描述需求，后端调用大模型判断是否可查询，并将只读 SQL 提交为异步任务。

## 核心目标

- 用户不用手写 SQL，只描述数据需求。
- 大模型先判断需求是否能由现有 `assets` 表完成。
- 可执行时生成只读 SQL，并创建 `ai_sql` 任务。
- AI 查询不直接返回结果，结果统一在任务列表查看。
- 后端必须校验 AI SQL，不能信任模型输出。

## 入口

| 接口 | 作用 |
| --- | --- |
| `POST /api/v1/ai/chat` | 前端 AI 执行聊天入口。 |
| `GET /api/v1/ai/mcp` | 给外部模型读取的轻量工具说明。 |
| `POST /api/v1/ai/mcp/submit-sql-query-task` | 外部模型提交只读 SQL 任务。 |

## 执行链路

```text
用户输入自然语言
  -> /api/v1/ai/chat
  -> ask_llm_for_query_decision
  -> LLM 返回 ask / reject / submit
  -> submit 时校验 SQL
  -> 创建 query_tasks 记录，task_type = ai_sql
  -> worker 异步执行
  -> 任务列表查看结果
```

## LLM 决策

大模型必须返回 JSON：

```json
{
  "action": "ask | reject | submit",
  "message": "给用户看的中文回复",
  "summary": "submit 时返回，任务列表展示用",
  "sql": "submit 时返回，只读 SELECT/WITH SQL"
}
```

三种动作：

| action | 含义 |
| --- | --- |
| `ask` | 条件不明确，需要追问。 |
| `reject` | 当前数据结构无法完成需求。 |
| `submit` | 可以完成，返回只读 SQL 并创建任务。 |

## 默认提示词约束

系统提示词要求模型遵守：

- 只能基于 `assets` 表和已知字段回答。
- 不存在的字段或指标必须拒绝，例如播放量、点赞数、销售额。
- 条件不明确时先追问，不直接提交任务。
- SQL 只能是单条 `SELECT` 或 `WITH`。
- SQL 返回列必须使用中文别名，例如 `count(*) AS "数量"`。
- `submit` 时返回 `summary`，用于任务列表展示具体任务名称。
- 不执行 SQL，不校验查询结果，只负责生成 SQL 和说明。

## 任务存储

AI SQL 任务写入 `query_tasks`：

```json
{
  "task_type": "ai_sql",
  "metric_config_id": null,
  "params": {
    "requirement": "统计各审核状态素材数量",
    "summary": "按审核状态统计素材数量",
    "sql": "SELECT status AS \"审核状态\", count(*) AS \"数量\" FROM assets GROUP BY status"
  },
  "status": "pending"
}
```

任务名称展示优先级：

```text
params.summary -> params.requirement -> "AI执行"
```

## SQL 安全校验

AI SQL 由 `app/services/ai_query.py` 校验。

主要规则：

- 去掉尾部分号。
- 剥离字符串字面量和注释后再做结构判断。
- 只允许单条 SQL。
- 只允许 `SELECT` 或 `WITH` 开头。
- 禁止写操作和高危函数。
- 执行时设置 `statement_timeout`，避免长查询拖垮 worker。

禁止关键字包括：

```text
insert, update, delete, drop, alter, truncate, create,
grant, revoke, copy, call, execute, merge, vacuum,
pg_read_file, pg_ls_dir, lo_import, dblink, pg_sleep
```

## 结果格式

worker 执行成功后，结果写入 `query_tasks.result`：

```json
{
  "columns": ["审核状态", "数量"],
  "rows": [
    ["approved", 120],
    ["pending", 30]
  ],
  "total_rows": 2
}
```

前端任务列表展开任务后展示该结果。

## 与配置化指标的区别

| 项 | 配置化指标 | AI 查询 |
| --- | --- | --- |
| 输入 | 表单配置 | 自然语言 |
| SQL 来源 | `query_builder` 生成 | LLM 生成 |
| 安全方式 | 字段白名单 + 参数绑定 | SQL 结构校验 + 黑名单 + 超时 |
| 是否保存指标配置 | 是 | 否 |
| 结果查看 | 同步执行或任务列表 | 任务列表 |

配置化指标更适合长期复用的稳定指标；AI 查询更适合临时探索和一次性问题；后续可对AI查询内容通过记忆模块实现复用
