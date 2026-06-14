"""查询任务 repository。

这里封装 query_tasks 的创建、详情、列表和失败重试。任务的实际抢占、
执行、退避重试由 app.worker 负责。
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ERR_NOT_FOUND, AppException
from app.repositories.metrics import get_metric
from app.models import QueryTask


def create_task(db: Session, payload) -> QueryTask:
    """创建普通指标查询任务，先确认指标存在，避免 worker 后续处理悬空任务。"""
    get_metric(db, payload.metric_config_id)  # 不存在则 404
    t = QueryTask(metric_config_id=payload.metric_config_id,
                  task_type=payload.task_type, params=payload.params, status="pending")
    db.add(t)
    db.commit()
    db.refresh(t)
    return t


def get_task(db: Session, task_id: int) -> QueryTask:
    """按主键获取任务，不存在时抛统一 404 业务异常。"""
    t = db.get(QueryTask, task_id)
    if t is None:
        raise AppException(ERR_NOT_FOUND, f"任务不存在: {task_id}")
    return t


def retry_task(db: Session, task_id: int) -> QueryTask:
    """重试失败任务：清空错误和重试次数，并立即放回 pending 队列。"""
    t = get_task(db, task_id)
    if t.status != "failed":
        raise AppException(ERR_NOT_FOUND, "仅失败任务可重试")
    t.status = "pending"
    t.retry_count = 0
    t.error_message = None
    t.next_run_at = func.now()
    db.commit()
    db.refresh(t)
    return t


def list_tasks(db: Session, *, status=None, metric_config_id=None,
               page=1, page_size=20) -> tuple[list[QueryTask], int]:
    """分页查询任务列表，返回当前页任务和总数。"""
    stmt = select(QueryTask)
    if status:
        stmt = stmt.where(QueryTask.status == status)
    if metric_config_id:
        stmt = stmt.where(QueryTask.metric_config_id == metric_config_id)
    stmt = stmt.order_by(QueryTask.created_at.desc())
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = list(db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).all())
    return items, total
