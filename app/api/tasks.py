"""查询任务 API。

任务接口只负责创建、分页查看、查看详情和失败重试；实际执行由 worker
轮询 query_tasks 表完成。
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.response import ok, paginate
from app.repositories import tasks as tasks_repo
from app.schemas import TaskCreate, TaskOut

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.post("")
def create(payload: TaskCreate, db: Session = Depends(get_db)):
    """创建普通指标查询任务，初始状态为 pending。"""
    t = tasks_repo.create_task(db, payload)
    return ok(TaskOut.model_validate(t).model_dump())


@router.get("")
def list_(db: Session = Depends(get_db),
          status: str | None = None,
          metric_config_id: int | None = None,
          page: int = Query(1, ge=1),
          page_size: int = Query(20, ge=1, le=100)):
    """分页查询任务列表，可按状态和指标 ID 过滤。"""
    items, total = tasks_repo.list_tasks(db, status=status, metric_config_id=metric_config_id,
                                   page=page, page_size=page_size)
    return paginate([TaskOut.model_validate(t).model_dump() for t in items],
                    total, page, page_size)


@router.get("/{task_id}")
def detail(task_id: int, db: Session = Depends(get_db)):
    """查询单个任务详情，包含结果或错误信息。"""
    t = tasks_repo.get_task(db, task_id)
    return ok(TaskOut.model_validate(t).model_dump())


@router.post("/{task_id}/retry")
def retry(task_id: int, db: Session = Depends(get_db)):
    """将失败任务重新置为 pending，交给 worker 再次执行。"""
    t = tasks_repo.retry_task(db, task_id)
    return ok(TaskOut.model_validate(t).model_dump())
