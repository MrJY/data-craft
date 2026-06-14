"""进程内任务 worker：后台线程轮询 query_tasks，认领并执行 pending 任务，失败按指数退避重试。"""
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, text, update

from app.core.config import settings
from app.models import QueryTask
from app.repositories.metrics import get_metric
from app.services.ai_query import execute_ai_sql
from app.services.query_builder import execute_config

_BACKOFF_BASE_SECONDS = 5


def func_now():
    """PG now()，作为表达式用于 where 比较。"""
    return text("now()")


def _claim_pending(session, batch_size: int) -> list[QueryTask]:
    """用 FOR UPDATE SKIP LOCKED 捞 pending 任务并就地标记 running，防多 worker 重复执行。"""
    stmt = (select(QueryTask)
            .where(QueryTask.status == "pending", QueryTask.next_run_at <= func_now())
            .order_by(QueryTask.created_at)
            .limit(batch_size)
            .with_for_update(skip_locked=True))
    tasks = list(session.scalars(stmt).all())
    for t in tasks:
        t.status = "running"
        t.started_at = datetime.now(timezone.utc)
    session.commit()
    return tasks


def _run_single(session, task: QueryTask) -> None:
    try:
        if task.task_type == "ai_sql":
            params = task.params or {}
            out = execute_ai_sql(
                session.connection(),
                params.get("sql", ""),
            )
        else:
            config = get_metric(session, task.metric_config_id)
            extra = task.params.get("extra_filters") if task.params else None
            out = execute_config(session.connection(), config, extra_filters=extra)
        task.status = "success"
        task.result = out
        task.error_message = None
        task.finished_at = datetime.now(timezone.utc)
    except Exception as exc:  # noqa: BLE001  worker 需兜住一切异常，写回失败状态
        session.rollback()
        task = session.get(QueryTask, task.id)
        task.retry_count += 1
        task.error_message = str(exc)
        if task.retry_count > task.max_retries:
            task.status = "failed"
            task.finished_at = datetime.now(timezone.utc)
        else:
            task.status = "pending"
            backoff = _BACKOFF_BASE_SECONDS * (2 ** (task.retry_count - 1))
            task.next_run_at = datetime.now(timezone.utc) + timedelta(seconds=backoff)
    session.commit()


def process_pending_batch(session_factory, batch_size: int = 5) -> int:
    session = session_factory()
    try:
        tasks = _claim_pending(session, batch_size)
        for t in tasks:
            _run_single(session, t)
        return len(tasks)
    finally:
        session.close()


def recover_orphans(session_factory, timeout_seconds: int = 300) -> int:
    session = session_factory()
    try:
        threshold = datetime.now(timezone.utc) - timedelta(seconds=timeout_seconds)
        result = session.execute(
            update(QueryTask)
            .where(QueryTask.status == "running", QueryTask.started_at < threshold)
            .values(status="pending"))
        session.commit()
        return result.rowcount or 0
    finally:
        session.close()


def run_loop(session_factory, stop_event: threading.Event) -> None:
    recover_orphans(session_factory, settings.orphan_timeout_seconds)
    while not stop_event.is_set():
        try:
            processed = process_pending_batch(session_factory, settings.worker_batch_size)
        except Exception:  # noqa: BLE001  轮询主循环必须永不崩
            processed = 0
        if processed == 0:
            stop_event.wait(settings.worker_poll_interval)


def start_worker(session_factory) -> tuple[threading.Thread, threading.Event]:
    stop_event = threading.Event()
    thread = threading.Thread(target=run_loop, args=(session_factory, stop_event), daemon=True)
    thread.start()
    return thread, stop_event
