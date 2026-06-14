"""数据集辅助 API。

当前主要给前端提供 facets：按数据集返回可枚举字段的去重值，
用于筛选条件下拉框。
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.response import ok
from app.repositories import metrics as metrics_repo

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.get("/{dataset}/facets")
def facets(dataset: str, db: Session = Depends(get_db)):
    """返回数据集各可枚举字段的去重值，供筛选下拉使用。"""
    # 字段范围和可枚举类型由 registry/repository 统一控制。
    return ok(metrics_repo.list_facets(db, dataset))
