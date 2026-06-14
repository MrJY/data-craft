"""配置式指标查询引擎。

把用户保存的指标配置转换为只读聚合 SQL，并在生成 SQL 前做字段白名单、
聚合、筛选、排序等语义校验。所有用户值都走 SQLAlchemy 参数绑定；
表名、列名则必须来自 registry 白名单并通过标识符校验。
"""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Connection

from app.core.errors import ERR_INVALID_CONFIG, AppException
from app.registry import FieldType, Op, get_dataset, get_field

AGG_FUNCS = {"count", "sum", "avg", "max", "min"}


def _ident_ok(name: str) -> bool:
    """校验 SQL 标识符只包含字母、数字和下划线。"""
    return bool(name) and name.replace("_", "").isalnum()


def _q(name: str) -> str:
    """给表名/列名加双引号；所有进入这里的标识符都必须先通过白名单。"""
    if not _ident_ok(name):
        raise AppException(ERR_INVALID_CONFIG, f"非法标识符: {name}")
    return f'"{name}"'


def measure_key(aggregation: str, field: str | None) -> str:
    """度量的结果列名（SQL alias）：count(*) → 'count'，其余 → '{agg}_{field}'。"""
    if aggregation == "count" and not field:
        return "count"
    return f"{aggregation}_{field}"


def measure_expr(aggregation: str, field: str | None) -> str:
    """度量的聚合表达式。count 无字段 → count(*)，否则 {agg}(q."field")。"""
    if aggregation == "count" and not field:
        return "count(*)"
    return f"{aggregation}(q.{_q(field)})"


def validate_metric(dataset_name, dimensions, filters, order_by, measures) -> None:
    """校验指标配置是否能被安全地转换为 SQL。"""
    get_dataset(dataset_name)

    if not measures:
        raise AppException(ERR_INVALID_CONFIG, "指标至少需要一个度量")

    keys: list[str] = []
    for m in measures:
        agg = m.get("aggregation")
        field = m.get("field")
        if agg not in AGG_FUNCS:
            raise AppException(ERR_INVALID_CONFIG, f"不支持的聚合方式: {agg}")
        if agg == "count":
            # count(*) 用 field=None 表示；如果指定字段，该字段仍必须具备 measure 能力。
            if field is not None:
                f = get_field(dataset_name, field)
                if not f.measure:
                    raise AppException(ERR_INVALID_CONFIG, f"字段 '{field}' 不可作为统计字段")
        else:
            if not field:
                raise AppException(ERR_INVALID_CONFIG, f"聚合 '{agg}' 必须指定统计字段")
            f = get_field(dataset_name, field)
            if not f.measure or f.type != FieldType.NUMBER:
                raise AppException(ERR_INVALID_CONFIG, f"字段 '{field}' 不是可聚合的数值度量")
        keys.append(measure_key(agg, field))

    if len(set(keys)) != len(keys):
        raise AppException(ERR_INVALID_CONFIG, "存在重复的度量（相同聚合方式与统计字段）")

    for d in dimensions:
        f = get_field(dataset_name, d)
        if not f.dimension:
            raise AppException(ERR_INVALID_CONFIG, f"字段 '{d}' 不允许作为分组维度")

    for flt in filters:
        fld = flt.get("field")
        op_raw = flt.get("op")
        f = get_field(dataset_name, fld)
        if not f.filter:
            raise AppException(ERR_INVALID_CONFIG, f"字段 '{fld}' 不允许作为筛选条件")
        try:
            op = Op(op_raw)
        except ValueError:
            raise AppException(ERR_INVALID_CONFIG, f"未知操作符: {op_raw}")
        if op not in f.ops:
            raise AppException(ERR_INVALID_CONFIG, f"字段 '{fld}' 不支持操作符 '{op_raw}'")
        if op in (Op.IN, Op.CONTAINS_ANY, Op.CONTAINS_ALL) and not isinstance(flt.get("value"), list):
            raise AppException(ERR_INVALID_CONFIG, f"操作符 {op_raw} 的值必须是数组")
        if op == Op.BETWEEN and (not isinstance(flt.get("value"), list) or len(flt["value"]) != 2):
            raise AppException(ERR_INVALID_CONFIG, "操作符 between 的值必须是 [下界, 上界]")

    allowed_sort = set(dimensions) | set(keys)
    for ob in order_by:
        # 排序只能引用 SELECT 中会出现的列，避免任意字段排序绕过白名单。
        if ob.get("field") not in allowed_sort:
            raise AppException(ERR_INVALID_CONFIG,
                               f"排序字段 '{ob.get('field')}' 必须是分组维度或某个度量")
        if ob.get("dir", "asc") not in ("asc", "desc"):
            raise AppException(ERR_INVALID_CONFIG, "排序方向必须是 asc 或 desc")


def _dim_expr(field_name: str, fields: dict) -> str:
    """返回维度在 SELECT/GROUP BY 中的表达式；数组维度使用展开后的别名列。"""
    if fields[field_name].type == FieldType.ARRAY:
        return f'q.{_q(field_name + "__u")}'
    return f'q.{_q(field_name)}'


def _build_where(filters: list, fields: dict) -> tuple[str, dict]:
    """把筛选条件转换为 WHERE 子句和参数字典。"""
    clauses: list[str] = []
    params: dict[str, Any] = {}
    i = 0
    for flt in filters:
        fld, op, val = flt["field"], flt["op"], flt.get("value")
        col = f'q.{_q(fld)}'
        if op == "eq":
            clauses.append(f"{col} = :p{i}"); params[f"p{i}"] = val; i += 1
        elif op == "neq":
            clauses.append(f"{col} <> :p{i}"); params[f"p{i}"] = val; i += 1
        elif op == "gt":
            clauses.append(f"{col} > :p{i}"); params[f"p{i}"] = val; i += 1
        elif op == "gte":
            clauses.append(f"{col} >= :p{i}"); params[f"p{i}"] = val; i += 1
        elif op == "lt":
            clauses.append(f"{col} < :p{i}"); params[f"p{i}"] = val; i += 1
        elif op == "lte":
            clauses.append(f"{col} <= :p{i}"); params[f"p{i}"] = val; i += 1
        elif op == "in":
            placeholders = []
            for v in val:
                placeholders.append(f":p{i}"); params[f"p{i}"] = v; i += 1
            clauses.append(f"{col} IN ({', '.join(placeholders)})")
        elif op == "between":
            clauses.append(f"{col} BETWEEN :p{i} AND :p{i + 1}")
            params[f"p{i}"], params[f"p{i + 1}"] = val[0], val[1]; i += 2
        elif op == "contains":
            # tags 列是 varchar[]，参数数组是 text[]，统一转 text[] 以匹配操作符
            clauses.append(f"{col}::text[] @> ARRAY[:p{i}]"); params[f"p{i}"] = val; i += 1
        elif op in ("contains_any", "contains_all"):
            placeholders = []
            for v in val:
                placeholders.append(f":p{i}"); params[f"p{i}"] = v; i += 1
            sql_op = "&&" if op == "contains_any" else "@>"
            clauses.append(f"{col}::text[] {sql_op} ARRAY[{', '.join(placeholders)}]")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


def measure_keys(measures) -> list[str]:
    """返回所有度量在结果集里的列名，顺序与 SELECT 保持一致。"""
    return [measure_key(m["aggregation"], m.get("field")) for m in measures]


def build_query(dataset_name, dimensions, filters, order_by, measures):
    """构造最终 SQL 和参数；调用方负责执行。"""
    validate_metric(dataset_name, dimensions, filters, order_by, measures)
    ds = get_dataset(dataset_name)
    table = ds["table"]
    fields = ds["fields"]

    array_dims = [d for d in dimensions if fields[d].type == FieldType.ARRAY]
    if array_dims:
        # 数组维度需要先 unnest，否则 GROUP BY 的单位会是整个数组而不是单个标签。
        unnest_cols = ", ".join(f'unnest(src.{_q(d)}) AS {_q(d + "__u")}' for d in array_dims)
        source = f"(SELECT src.*, {unnest_cols} FROM {_q(table)} src) q"
    else:
        source = f"{_q(table)} q"

    select_parts = [f"{_dim_expr(d, fields)} AS {_q(d)}" for d in dimensions]
    for m in measures:
        agg, field = m["aggregation"], m.get("field")
        select_parts.append(f"{measure_expr(agg, field)} AS {_q(measure_key(agg, field))}")

    where, params = _build_where(filters, fields)
    group = (" GROUP BY " + ", ".join(_dim_expr(d, fields) for d in dimensions)) if dimensions else ""
    order = ""
    if order_by:
        order = " ORDER BY " + ", ".join(f'{_q(ob["field"])} {ob.get("dir", "asc")}' for ob in order_by)

    sql = f"SELECT {', '.join(select_parts)} FROM {source}{where}{group}{order}"
    return sql, params


def _jsonable(v: Any) -> Any:
    """把数据库结果中的 Decimal/datetime 转成 JSON 可序列化值。"""
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, datetime):
        return v.isoformat()
    return v


def run_metric(conn: Connection, dataset_name, dimensions, filters, order_by, measures) -> dict:
    """执行指标查询，返回前端和任务结果共用的 columns/rows/total_rows 结构。"""
    sql, params = build_query(dataset_name, dimensions, filters, order_by, measures)
    result = conn.execute(text(sql), params)
    rows = [[_jsonable(c) for c in row] for row in result.fetchall()]
    columns = list(dimensions) + measure_keys(measures)
    return {"columns": columns, "rows": rows, "total_rows": len(rows)}


def execute_config(conn: Connection, config, extra_filters: list | None = None) -> dict:
    """执行已持久化的指标配置，可叠加一次性的运行时筛选条件。"""
    filters = list(config.filters or [])
    if extra_filters:
        filters = filters + extra_filters
    return run_metric(conn, config.source_dataset, list(config.dimensions or []),
                      filters, list(config.order_by or []), list(config.measures or []))
