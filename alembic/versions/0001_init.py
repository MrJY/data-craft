"""init schema

初始化数据库 schema：
创建素材表(assets)
指标配置表(metric_configs)
查询任务表(query_tasks)

Revision ID: 0001
Revises:
Create Date: 2026-06-12
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql  # PG 专用类型：ARRAY、JSONB、GIN 索引

# ---- Alembic 版本元数据（迁移链定位用，勿手改）----
revision = "0001"          # 当前迁移版本号
down_revision = None       # 上一个版本；None 表示这是首个迁移（链的起点）
branch_labels = None       # 分支标签，单线迁移不用
depends_on = None          # 跨分支依赖，无


def upgrade():
    """正向迁移：建表。alembic upgrade head 时执行。"""

    # ===== assets：素材表（业务数据，查询的源表）=====
    op.create_table(
        "assets",
        # asset_id 业务主键（如 A10001），用字符串而非自增，便于外部对接
        sa.Column("asset_id", sa.String(32), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),                    # 素材标题
        sa.Column("uploader", sa.String(64), nullable=False),                  # 上传人
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),  # 上传时间（带时区）
        sa.Column("file_size_bytes", sa.BigInteger, nullable=False),           # 文件大小(字节)，BigInteger 防溢出
        sa.Column("status", sa.String(16), nullable=False),                    # 审核状态，取值受下方 CheckConstraint 约束
        # tags 标签数组：用 PG 原生 ARRAY，server_default="{}" 即空数组（不是 NULL）
        sa.Column("tags", postgresql.ARRAY(sa.String), nullable=False, server_default="{}"),
        sa.Column("city", sa.String(32), nullable=False),                      # 城市
        sa.Column("platform", sa.String(32), nullable=False),                  # 投放平台
        sa.Column("duration_seconds", sa.Integer, nullable=False),             # 视频时长(秒)
        # created_at 入库时间，server_default=now() 由数据库自动填充
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        # 数据库层兜底校验审核状态，防止非法值落库（与 ORM 层 CheckConstraint 对应）
        sa.CheckConstraint("status IN ('approved','rejected','pending')", name="ck_assets_status"),
    )
    # 下列均为高频筛选/分组字段，建普通 B-tree 索引加速查询
    op.create_index("idx_assets_status", "assets", ["status"])
    op.create_index("idx_assets_uploader", "assets", ["uploader"])
    op.create_index("idx_assets_city", "assets", ["city"])
    op.create_index("idx_assets_platform", "assets", ["platform"])
    op.create_index("idx_assets_uploaded_at", "assets", ["uploaded_at"])
    # tags 是数组，用 GIN 索引才能高效支持「包含某标签」(contains/@>) 的查询
    op.create_index("idx_assets_tags", "assets", ["tags"], postgresql_using="gin")

    # ===== metric_configs：指标配置表（用户在前端配置的查询规则）=====
    op.create_table(
        "metric_configs",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),  # 自增主键
        sa.Column("name", sa.String(128), nullable=False, unique=True),        # 指标名称，唯一
        sa.Column("description", sa.Text),                                     # 描述，可空
        sa.Column("source_dataset", sa.String(64), nullable=False),           # 数据集名（对应 registry，目前为 assets）
        # JSONB 字段存放结构化配置，server_default 给出空集合默认值：
        sa.Column("measures", postgresql.JSONB, nullable=False, server_default="[]"),    # 多度量 [{aggregation,field}]
        sa.Column("dimensions", postgresql.JSONB, nullable=False, server_default="[]"),  # 分组维度，如 ["uploader"]
        sa.Column("filters", postgresql.JSONB, nullable=False, server_default="[]"),     # 筛选条件 [{field,op,value}]
        sa.Column("order_by", postgresql.JSONB, nullable=False, server_default="[]"),    # 排序 [{field,dir}]
        sa.Column("enabled", sa.Boolean, nullable=False, server_default=sa.text("true")), # 是否启用
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        # updated_at 仅设建表默认值；自动更新由 ORM 的 onupdate 负责（迁移层不处理触发器）
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    # 列表页按启用状态过滤，建索引
    op.create_index("idx_metric_enabled", "metric_configs", ["enabled"])

    # ===== query_tasks：查询任务表（异步执行队列，worker 轮询消费）=====
    op.create_table(
        "query_tasks",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("task_type", sa.String(16), server_default="query"),        # 任务类型：query/export
        # query 任务关联指标配置；ai_sql 任务不依赖指标配置，因此允许为空
        sa.Column("metric_config_id", sa.BigInteger,
                  sa.ForeignKey("metric_configs.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("params", postgresql.JSONB, nullable=False, server_default="{}"), # 执行参数（如附加筛选/AI SQL）
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"), # 状态机：见下方约束
        sa.Column("result", postgresql.JSONB),                                # 成功时的查询结果，可空
        sa.Column("error_message", sa.Text),                                  # 失败原因，可空
        sa.Column("retry_count", sa.Integer, nullable=False, server_default="0"), # 已重试次数
        sa.Column("max_retries", sa.Integer, nullable=False, server_default="3"), # 最大重试次数
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()), # 下次可执行时间
        sa.Column("started_at", sa.DateTime(timezone=True)),                  # 开始执行时间，可空
        sa.Column("finished_at", sa.DateTime(timezone=True)),                 # 完成时间，可空
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        # 约束任务状态机的合法取值
        sa.CheckConstraint("status IN ('pending','running','success','failed')", name="ck_task_status"),
    )
    op.create_index("idx_tasks_status", "query_tasks", ["status"])              # worker 按 status 拉取待执行任务
    op.create_index("idx_tasks_metric", "query_tasks", ["metric_config_id"])   # 按指标查任务
    op.create_index("idx_tasks_created", "query_tasks", ["created_at"])        # 列表页按创建时间排序/分页


def downgrade():
    """回滚迁移：删表。alembic downgrade 时执行。

    删除顺序与建表相反：先删有外键的 query_tasks，再删被引用的 metric_configs，
    最后删 assets，避免外键依赖导致删除失败。
    """
    op.drop_table("query_tasks")
    op.drop_table("metric_configs")
    op.drop_table("assets")
