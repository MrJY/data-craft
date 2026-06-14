"""数据集与字段白名单注册表。

集中声明可查询的数据集、字段类型及各字段允许的角色（维度/度量/筛选）与算子，
查询引擎只认这里登记的字段，是防止任意列/任意算子注入的安全边界。
"""
from dataclasses import dataclass, field
from enum import Enum

from app.core.errors import ERR_INVALID_CONFIG, AppException


class FieldType(str, Enum):
    """字段数据类型，决定可用算子与 SQL 生成方式。"""
    STRING = "string"
    NUMBER = "number"
    DATETIME = "datetime"
    ARRAY = "array"


class Op(str, Enum):
    """筛选算子白名单。"""
    EQ = "eq"
    NEQ = "neq"
    IN = "in"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    BETWEEN = "between"
    CONTAINS = "contains"          # 数组包含某一个值：tags @> ARRAY[v]
    CONTAINS_ANY = "contains_any"  # 数组与给定集合有交集（任一）：tags && ARRAY[...]
    CONTAINS_ALL = "contains_all"  # 数组包含给定集合全部：tags @> ARRAY[...]


@dataclass(frozen=True)
class Field:
    """单个字段的能力声明：类型、可充当的角色，以及作为筛选项时允许的算子。"""
    type: FieldType
    dimension: bool = False  # 可作为分组维度
    measure: bool = False    # 可作为聚合度量
    filter: bool = False     # 可作为筛选条件
    ops: tuple[Op, ...] = field(default_factory=tuple)  # 作筛选时允许的算子集合


# 已登记的数据集：键为数据集名，table 为物理表名，fields 为字段白名单
DATASETS: dict[str, dict] = {
    "assets": {
        "table": "assets",
        "fields": {
            "status": Field(FieldType.STRING, dimension=True, filter=True, ops=(Op.EQ, Op.NEQ, Op.IN)),
            "uploader": Field(FieldType.STRING, dimension=True, filter=True, ops=(Op.EQ, Op.IN)),
            "city": Field(FieldType.STRING, dimension=True, filter=True, ops=(Op.EQ, Op.IN)),
            "platform": Field(FieldType.STRING, dimension=True, filter=True, ops=(Op.EQ, Op.IN)),
            "file_size_bytes": Field(FieldType.NUMBER, measure=True, filter=True,
                                     ops=(Op.EQ, Op.GT, Op.GTE, Op.LT, Op.LTE)),
            "duration_seconds": Field(FieldType.NUMBER, measure=True, filter=True,
                                      ops=(Op.GT, Op.GTE, Op.LT, Op.LTE, Op.BETWEEN)),
            "uploaded_at": Field(FieldType.DATETIME, filter=True, ops=(Op.GTE, Op.LTE, Op.BETWEEN)),
            "tags": Field(FieldType.ARRAY, dimension=True, filter=True,
                          ops=(Op.CONTAINS_ANY, Op.CONTAINS_ALL)),
        },
    }
}


def get_dataset(name: str) -> dict:
    """按名取数据集定义，未登记则抛配置错误。"""
    ds = DATASETS.get(name)
    if ds is None:
        raise AppException(ERR_INVALID_CONFIG, f"未知数据集: {name}")
    return ds


def get_field(dataset_name: str, field_name: str) -> Field:
    """按数据集+字段名取字段定义，不在白名单内则抛配置错误。"""
    ds = get_dataset(dataset_name)
    f = ds["fields"].get(field_name)
    if f is None:
        raise AppException(ERR_INVALID_CONFIG, f"字段 '{field_name}' 不存在于数据集 '{dataset_name}'")
    return f
