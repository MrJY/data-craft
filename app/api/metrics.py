"""指标配置 API。

提供指标的增删改查、启停，以及同步执行入口。路由层保持轻薄：
配置语义校验由 metrics repository 和 query_builder 负责。
"""

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.response import ok, paginate
from app.repositories import metrics as metrics_repo
from app.services.query_builder import execute_config
from app.schemas import (MetricCreate, MetricOut, MetricUpdate, RunRequest, StatusUpdate)

router = APIRouter(prefix="/metrics", tags=["metrics"])


@router.post("")
def create(payload: MetricCreate, db: Session = Depends(get_db)):
    """创建指标配置，并返回可序列化的指标详情。"""
    m = metrics_repo.create_metric(db, payload)
    return ok(MetricOut.model_validate(m).model_dump())


@router.get("")
def list_(db: Session = Depends(get_db),
          enabled: bool | None = None,
          keyword: str | None = None,
          page: int = Query(1, ge=1),
          page_size: int = Query(20, ge=1, le=100),
          sort: str = "created_at:desc"):
    """分页查询指标配置列表，支持启停状态、关键词和排序。"""
    items, total = metrics_repo.list_metrics(db, enabled=enabled, keyword=keyword,
                                     page=page, page_size=page_size, sort=sort)
    return paginate([MetricOut.model_validate(m).model_dump() for m in items],
                    total, page, page_size)


@router.put("/{metric_id}")
def update(metric_id: int, payload: MetricUpdate, db: Session = Depends(get_db)):
    """更新指标配置；repository 会重新校验字段、度量、筛选和排序是否合法。"""
    m = metrics_repo.update_metric(db, metric_id, payload)
    return ok(MetricOut.model_validate(m).model_dump())


@router.patch("/{metric_id}/status")
def set_status(metric_id: int, payload: StatusUpdate, db: Session = Depends(get_db)):
    """启用或停用指标配置。停用指标不能被同步执行。"""
    m = metrics_repo.set_status(db, metric_id, payload.enabled)
    return ok(MetricOut.model_validate(m).model_dump())


@router.delete("/{metric_id}")
def delete(metric_id: int, db: Session = Depends(get_db)):
    """删除未被任务引用的指标；已产生任务的指标只能停用。"""
    metrics_repo.delete_metric(db, metric_id)
    return ok()


@router.post("/{metric_id}/run")
def run(metric_id: int, payload: RunRequest = Body(default=RunRequest()),
        db: Session = Depends(get_db)):
    """同步执行指标查询，返回 columns/rows/total_rows 结构。"""
    from app.core.errors import ERR_METRIC_DISABLED, AppException
    m = metrics_repo.get_metric(db, metric_id)
    if not m.enabled:
        raise AppException(ERR_METRIC_DISABLED, "指标已停用，无法执行")
    # 附加筛选只参与本次执行，不会写回指标配置。
    extra = [f.model_dump() for f in payload.extra_filters]
    out = execute_config(db.connection(), m, extra_filters=extra)
    return ok(out)
