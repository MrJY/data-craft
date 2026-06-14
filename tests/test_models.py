from datetime import datetime, timezone

from app.models import Asset, MetricConfig


def test_insert_and_read_asset(db):
    db.add(Asset(asset_id="A1", title="t", uploader="张三",
                 uploaded_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
                 file_size_bytes=100, status="approved", tags=["活动", "短视频"],
                 city="上海", platform="抖音", duration_seconds=35))
    db.commit()
    a = db.get(Asset, "A1")
    assert a.tags == ["活动", "短视频"]


def test_metric_config_defaults(db):
    m = MetricConfig(name="m1", source_dataset="assets",
                     measures=[{"aggregation": "count", "field": None}])
    db.add(m)
    db.commit()
    assert m.enabled is True
