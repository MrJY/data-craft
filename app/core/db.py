"""数据库基础设施。

集中创建 SQLAlchemy engine、SessionLocal 和 Declarative Base，供 API 依赖、
worker、seed、测试夹具复用。
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import settings

# pool_pre_ping 避免长时间空闲连接被 PostgreSQL 断开后首次请求报错。
engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)

# expire_on_commit=False 让提交后仍可直接序列化 ORM 对象，减少路由层重复 refresh。
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


class Base(DeclarativeBase):
    """所有 ORM model 的声明式基类；Alembic 也从这里读取 metadata。"""

    pass


def get_db() -> Iterator[Session]:
    """FastAPI 数据库依赖：每个请求独立 session，请求结束后关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
