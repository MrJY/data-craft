"""AI 查询 API。

AI 入口不直接执行查询结果读取：大模型只负责判断需求并生成只读 SQL，
后端校验 SQL 后创建 ai_sql 任务，结果仍由任务列表查看。
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.response import ok
from app.models import QueryTask
from app.registry import DATASETS
from app.services.ai_query import normalize_ai_sql
from app.services.llm import ask_llm_for_query_decision
from app.schemas import AiChatOut, AiChatRequest, AiSqlTaskCreate, TaskOut

router = APIRouter(prefix="/ai", tags=["ai"])


def _create_ai_sql_task(db: Session, *, requirement: str, sql: str,
                        summary: str | None = None) -> QueryTask:
    """校验并持久化 AI SQL 任务，worker 后续按 ai_sql 类型执行。"""
    task = QueryTask(
        task_type="ai_sql",
        metric_config_id=None,
        params={
            "requirement": requirement,
            "summary": summary or requirement,
            # normalize_ai_sql 会拦截多语句、写操作和高危函数。
            "sql": normalize_ai_sql(sql),
        },
        status="pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("/mcp")
def mcp_manifest():
    """给大模型读取的轻量 MCP 工具说明：只提交任务，不返回查询结果。"""
    return ok({
        "tools": [
            {
                "name": "submit_sql_query_task",
                "description": "根据用户数据需求提交只读 SQL 查询任务。工具只返回任务 ID，查询结果到任务列表查看。",
                "input_schema": {
                    "type": "object",
                    "required": ["requirement", "sql"],
                    "properties": {
                        "requirement": {"type": "string", "description": "用户原始数据需求"},
                        "sql": {"type": "string", "description": "只允许 SELECT 或 WITH 查询"},
                    },
                },
                "output_schema": {
                    "type": "object",
                    "properties": {
                        "task_id": {"type": "integer"},
                        "status": {"type": "string"},
                    },
                },
            }
        ],
        "datasets": DATASETS,
        "rules": [
            "先判断需求是否能由 assets 表完成，不能完成时要解释原因",
            "字段含义或条件不明确时先追问，不要提交任务",
            "只生成只读 SELECT/WITH SQL",
            "SQL 返回列必须使用中文别名，例如 count(*) AS \"数量\"",
            "不要执行结果校验",
            "不要通过工具获取查询数据，任务结果由用户在任务列表查看",
        ],
    })


@router.post("/mcp/submit-sql-query-task")
def submit_sql_query_task(payload: AiSqlTaskCreate, db: Session = Depends(get_db)):
    """MCP 风格工具入口：外部模型提交只读 SQL，后端只创建任务。"""
    task = _create_ai_sql_task(
        db,
        requirement=payload.requirement,
        sql=payload.sql,
    )
    return ok(TaskOut.model_validate(task).model_dump())


@router.post("/chat")
def chat(payload: AiChatRequest, db: Session = Depends(get_db)):
    """面向前端聊天框的入口：调用 LLM 决策 ask/reject/submit。"""
    decision = ask_llm_for_query_decision(
        messages=[m.model_dump() for m in payload.messages],
    )

    action = decision["action"]
    message = decision.get("message") or "已分析完成"
    task_out = None
    if action == "submit":
        # 只用最后一条用户消息作为任务需求快照，完整上下文只传给 LLM 做判断。
        requirement = payload.messages[-1].content
        task = _create_ai_sql_task(
            db,
            requirement=requirement,
            sql=decision.get("sql", ""),
            summary=decision.get("summary") or message,
        )
        task_out = TaskOut.model_validate(task)

    return ok(AiChatOut(action=action, message=message, task=task_out).model_dump())
