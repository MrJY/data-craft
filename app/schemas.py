"""API 请求/响应的 Pydantic 模型，负责入参校验与出参序列化。"""
from typing import Any, Literal

from pydantic import BaseModel, Field


# ---- 指标配置的组成单元 ----

class FilterItem(BaseModel):
    """单条筛选条件：字段 + 算子 + 值（between/in 等用列表）。"""
    field: str
    op: str
    value: Any = None


class OrderItem(BaseModel):
    """单条排序：字段 + 升降序。"""
    field: str
    dir: Literal["asc", "desc"] = "asc"


class MeasureItem(BaseModel):
    """单个度量：聚合函数 + 字段（count 可不带字段）。"""
    aggregation: Literal["count", "sum", "avg", "max", "min"]
    field: str | None = None


# ---- 指标配置增删改查 ----

class MetricCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    description: str | None = None
    source_dataset: str = "assets"
    measures: list[MeasureItem] = []
    dimensions: list[str] = []
    filters: list[FilterItem] = []
    order_by: list[OrderItem] = []


class MetricUpdate(MetricCreate):
    """更新指标，字段与创建一致。"""
    pass


class MetricOut(BaseModel):
    """指标配置出参，含启用状态。"""
    id: int
    name: str
    description: str | None
    source_dataset: str
    measures: list
    dimensions: list
    filters: list
    order_by: list
    enabled: bool

    model_config = {"from_attributes": True}


class StatusUpdate(BaseModel):
    """启用/停用指标。"""
    enabled: bool


class RunRequest(BaseModel):
    """同步执行指标时附加的临时筛选（不改动配置本身）。"""
    extra_filters: list[FilterItem] = []


# ---- 任务与 AI ----

class TaskCreate(BaseModel):
    """创建基于已有指标的异步任务。"""
    metric_config_id: int
    task_type: Literal["query", "export"] = "query"
    params: dict = {}


class AiSqlTaskCreate(BaseModel):
    """AI 生成 SQL 后创建的任务：保存原始需求与只读 SQL。"""
    requirement: str = Field(min_length=1, max_length=2000)
    sql: str = Field(min_length=1, max_length=10000)


class AiChatMessage(BaseModel):
    """AI 聊天的单条消息。"""
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class AiChatRequest(BaseModel):
    """AI 聊天请求：携带多轮上下文消息。"""
    messages: list[AiChatMessage] = Field(min_length=1, max_length=20)


class TaskOut(BaseModel):
    """任务出参，含状态、结果与重试信息。"""
    id: int
    task_type: str
    metric_config_id: int | None
    task_name: str | None = None
    status: str
    result: dict | None
    error_message: str | None
    retry_count: int
    max_retries: int
    started_at: Any = None
    finished_at: Any = None
    created_at: Any = None

    model_config = {"from_attributes": True}


class AiChatOut(BaseModel):
    """AI 聊天响应：action 表示追问/拒绝/已提交任务，submit 时附带 task。"""
    action: Literal["ask", "reject", "submit"]
    message: str
    task: TaskOut | None = None
