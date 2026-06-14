from datetime import datetime, timezone

from app.models import Asset


def _seed_assets(db):
    data = [
        ("A1", "approved", "张三", 100), ("A2", "approved", "张三", 300),
        ("A3", "pending", "李四", 200), ("A4", "approved", "李四", 400),
    ]
    for aid, st, up, sz in data:
        db.add(Asset(asset_id=aid, title="t", uploader=up,
                     uploaded_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
                     file_size_bytes=sz, status=st, tags=["活动"], city="上海",
                     platform="抖音", duration_seconds=30))
    db.commit()


def _create(client):
    payload = {
        "name": "已通过素材各上传人平均文件大小",
        "source_dataset": "assets",
        "measures": [{"aggregation": "avg", "field": "file_size_bytes"}],
        "dimensions": ["uploader"],
        "filters": [{"field": "status", "op": "eq", "value": "approved"}],
        "order_by": [{"field": "avg_file_size_bytes", "dir": "desc"}],
    }
    return client.post("/api/v1/metrics", json=payload).json()["data"]["id"]


def test_run_returns_aggregated_rows(client, db):
    _seed_assets(db)
    cid = _create(client)
    r = client.post(f"/api/v1/metrics/{cid}/run", json={})
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["columns"] == ["uploader", "avg_file_size_bytes"]
    result = {row[0]: row[1] for row in data["rows"]}
    assert result["张三"] == 200.0
    assert result["李四"] == 400.0


def test_run_with_extra_filter(client, db):
    _seed_assets(db)
    cid = _create(client)
    r = client.post(f"/api/v1/metrics/{cid}/run",
                    json={"extra_filters": [{"field": "uploader", "op": "eq", "value": "张三"}]})
    result = {row[0]: row[1] for row in r.json()["data"]["rows"]}
    assert result == {"张三": 200.0}


def test_run_disabled_metric_returns_422(client, db):
    cid = _create(client)
    client.patch(f"/api/v1/metrics/{cid}/status", json={"enabled": False})
    r = client.post(f"/api/v1/metrics/{cid}/run", json={})
    assert r.status_code == 422
    assert r.json()["code"] == 42202


def test_run_missing_metric_returns_404(client):
    r = client.post("/api/v1/metrics/9999/run", json={})
    assert r.status_code == 404
