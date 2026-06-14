"""指标配置 repository。

这里封装 metric_configs 的增删改查、名称唯一约束、删除引用保护，
以及前端筛选下拉需要的数据集 facets 查询。
"""

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.errors import (ERR_METRIC_IN_USE, ERR_NAME_CONFLICT, ERR_NOT_FOUND, AppException)
from app.models import MetricConfig, QueryTask
from app.services.query_builder import _q, validate_metric
from app.registry import FieldType, get_dataset

_SORTABLE = {"created_at", "updated_at", "name"}


def _payload_to_dict(payload) -> dict:
    """把 Pydantic schema 转为 ORM 可直接写入的普通 dict。"""
    return {
        "name": payload.name,
        "description": payload.description,
        "source_dataset": payload.source_dataset,
        "measures": [m.model_dump() for m in payload.measures],
        "dimensions": payload.dimensions,
        "filters": [f.model_dump() for f in payload.filters],
        "order_by": [o.model_dump() for o in payload.order_by],
    }


def _validate(data: dict) -> None:
    """复用查询构造器的语义校验，保证入库配置后续一定能生成安全 SQL。"""
    validate_metric(data["source_dataset"], data["dimensions"], data["filters"],
                    data["order_by"], data["measures"])


def get_metric(db: Session, metric_id: int) -> MetricConfig:
    """按主键获取指标，不存在时抛统一 404 业务异常。"""
    m = db.get(MetricConfig, metric_id)
    if m is None:
        raise AppException(ERR_NOT_FOUND, f"指标不存在: {metric_id}")
    return m


def create_metric(db: Session, payload) -> MetricConfig:
    """创建指标配置：先做语义校验和名称唯一检查，再持久化。"""
    data = _payload_to_dict(payload)
    _validate(data)
    if db.scalar(select(MetricConfig).where(MetricConfig.name == data["name"])):
        raise AppException(ERR_NAME_CONFLICT, f"指标名已存在: {data['name']}")
    m = MetricConfig(**data)
    db.add(m)
    db.commit()
    db.refresh(m)
    return m


def update_metric(db: Session, metric_id: int, payload) -> MetricConfig:
    """更新指标配置：完整替换配置字段，并排除自身做重名检查。"""
    m = get_metric(db, metric_id)
    data = _payload_to_dict(payload)
    _validate(data)
    dup = db.scalar(select(MetricConfig).where(
        MetricConfig.name == data["name"], MetricConfig.id != metric_id))
    if dup:
        raise AppException(ERR_NAME_CONFLICT, f"指标名已存在: {data['name']}")
    for k, v in data.items():
        setattr(m, k, v)
    db.commit()
    db.refresh(m)
    return m


def set_status(db: Session, metric_id: int, enabled: bool) -> MetricConfig:
    """更新指标启停状态。停用后的执行拦截由 API/run 入口负责。"""
    m = get_metric(db, metric_id)
    m.enabled = enabled
    db.commit()
    db.refresh(m)
    return m


def delete_metric(db: Session, metric_id: int) -> None:
    """删除指标配置；已被历史任务引用时禁止删除，避免任务记录悬空。"""
    m = get_metric(db, metric_id)
    in_use = db.scalar(select(func.count()).select_from(QueryTask).where(
        QueryTask.metric_config_id == metric_id))
    if in_use:
        raise AppException(ERR_METRIC_IN_USE, "指标已被任务引用，无法删除，请改用停用")
    db.delete(m)
    db.commit()


def list_facets(db: Session, dataset_name: str) -> dict[str, list]:
    """返回各可枚举字段的去重值，供前端筛选下拉使用。

    可枚举字段 = 数据集里 dimension 且类型为 STRING/ARRAY 的字段
    （状态/上传人/城市/平台/标签）。ARRAY 字段先 unnest 再去重。
    """
    ds = get_dataset(dataset_name)
    table = ds["table"]
    facets: dict[str, list] = {}
    for name, f in ds["fields"].items():
        if not f.dimension or f.type not in (FieldType.STRING, FieldType.ARRAY):
            continue
        col = _q(name)
        if f.type == FieldType.ARRAY:
            # ARRAY 字段不能直接 DISTINCT 整个数组；先 unnest 成单个标签再去重。
            sql = (f"SELECT DISTINCT v FROM "
                   f"(SELECT unnest({col}) AS v FROM {_q(table)}) s "
                   f"WHERE v IS NOT NULL ORDER BY v")
        else:
            sql = (f"SELECT DISTINCT {col} AS v FROM {_q(table)} "
                   f"WHERE {col} IS NOT NULL ORDER BY {col}")
        facets[name] = [r[0] for r in db.execute(text(sql)).all()]
    return facets


def list_metrics(db: Session, *, enabled=None, keyword=None, page=1, page_size=20,
                 sort="created_at:desc") -> tuple[list[MetricConfig], int]:
    """分页查询指标配置，返回当前页数据和总数。"""
    stmt = select(MetricConfig)
    if enabled is not None:
        stmt = stmt.where(MetricConfig.enabled == enabled)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(or_(MetricConfig.name.ilike(like),
                              MetricConfig.description.ilike(like)))
    field, _, direction = sort.partition(":")
    if field not in _SORTABLE:
        # sort 来自查询参数，只允许白名单字段，非法值回退到创建时间。
        field = "created_at"
    col = getattr(MetricConfig, field)
    stmt = stmt.order_by(col.desc() if direction != "asc" else col.asc())

    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = list(db.scalars(stmt.limit(page_size).offset((page - 1) * page_size)).all())
    return items, total
