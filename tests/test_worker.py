from datetime import datetime, timedelta, timezone

import pytest

from app.models import Asset, MetricConfig, QueryTask
from app.worker import process_pending_batch, recover_orphans
from tests.conftest import make_session


def _seed_metric_and_assets(db) -> int:
    db.add(Asset(asset_id="A1", title="t", uploader="张三",
                 uploaded_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
                 file_size_bytes=100, status="approved", tags=["活动"],
                 city="上海", platform="抖音", duration_seconds=30))
    m = MetricConfig(name="各审核状态素材数量", source_dataset="assets",
                     measures=[{"aggregation": "count", "field": None}],
                     dimensions=["status"], filters=[], order_by=[])
    db.add(m)
    db.commit()
    return m.id


def test_process_success(db):
    cid = _seed_metric_and_assets(db)
    db.add(QueryTask(metric_config_id=cid, task_type="query", status="pending"))
    db.commit()

    n = process_pending_batch(make_session, batch_size=5)
    assert n == 1

    db.expire_all()
    task = db.query(QueryTask).first()
    assert task.status == "success"
    assert task.result["columns"] == ["status", "count"]
    assert task.started_at is not None and task.finished_at is not None


def test_process_ai_sql_success(db):
    db.add(Asset(asset_id="A1", title="t", uploader="张三",
                 uploaded_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
                 file_size_bytes=100, status="approved", tags=["活动"],
                 city="上海", platform="抖音", duration_seconds=30))
    db.add(QueryTask(
        metric_config_id=None,
        task_type="ai_sql",
        status="pending",
        params={
            "sql": "SELECT status, count(*) AS value FROM assets GROUP BY status",
        },
    ))
    db.commit()

    n = process_pending_batch(make_session, batch_size=5)
    assert n == 1

    db.expire_all()
    task = db.query(QueryTask).first()
    assert task.status == "success"
    assert task.result["columns"] == ["status", "value"]
    assert task.result["rows"] == [["approved", 1]]


def test_process_failure_then_retry_scheduling(db, monkeypatch):
    cid = _seed_metric_and_assets(db)
    db.add(QueryTask(metric_config_id=cid, status="pending", max_retries=2))
    db.commit()

    import app.worker as worker_mod

    def boom(*a, **k):
        raise RuntimeError("exec failed")

    monkeypatch.setattr(worker_mod, "execute_config", boom)

    process_pending_batch(make_session, batch_size=5)
    db.expire_all()
    task = db.query(QueryTask).first()
    assert task.status == "pending"      # 未达上限，重新排队
    assert task.retry_count == 1
    assert "exec failed" in task.error_message


def test_process_failure_exhausts_to_failed(db, monkeypatch):
    cid = _seed_metric_and_assets(db)
    t = QueryTask(metric_config_id=cid, status="pending", max_retries=0)
    db.add(t)
    db.commit()

    import app.worker as worker_mod
    monkeypatch.setattr(worker_mod, "execute_config",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))

    process_pending_batch(make_session, batch_size=5)
    db.expire_all()
    task = db.query(QueryTask).first()
    assert task.status == "failed"


def test_recover_orphans_resets_stuck_running(db):
    cid = _seed_metric_and_assets(db)
    old = datetime.now(timezone.utc) - timedelta(seconds=600)
    db.add(QueryTask(metric_config_id=cid, status="running", started_at=old))
    db.commit()

    recover_orphans(make_session, timeout_seconds=300)
    db.expire_all()
    task = db.query(QueryTask).first()
    assert task.status == "pending"
