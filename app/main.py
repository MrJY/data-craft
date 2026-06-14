"""FastAPI 应用入口：装配异常处理器、注册各业务路由、按需启动后台 worker，并挂载前端 SPA。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError

from app.api.ai import router as ai_router
from app.api.datasets import router as datasets_router
from app.api.metrics import router as metrics_router
from app.api.tasks import router as tasks_router
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import (
    AppException,
    app_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.spa import mount_spa
from app.worker import start_worker

# 保存后台 worker 线程与停止信号，供 lifespan 关闭时优雅停机
_worker_state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时拉起 worker 线程，退出时置停止位并等待线程结束。"""
    if settings.worker_enabled:
        thread, stop_event = start_worker(SessionLocal)
        _worker_state["thread"] = thread
        _worker_state["stop"] = stop_event
    yield
    if _worker_state.get("stop"):
        _worker_state["stop"].set()
        _worker_state["thread"].join(timeout=5)


app = FastAPI(title="指标配置后台服务", lifespan=lifespan)
app.add_exception_handler(AppException, app_exception_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)
app.include_router(metrics_router, prefix="/api/v1")
app.include_router(tasks_router, prefix="/api/v1")
app.include_router(datasets_router, prefix="/api/v1")
app.include_router(ai_router, prefix="/api/v1")


@app.get("/health")
def health():
    return {"status": "ok"}


# 必须最后挂载：catch-all 静态/ SPA 兜底路由不能抢在 API 路由前面
mount_spa(app)
