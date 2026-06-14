import pytest

from app.core.errors import AppException
from app.services.query_builder import build_query, validate_metric

COUNT = [{"aggregation": "count", "field": None}]


def test_validate_rejects_non_dimension_as_dimension():
    with pytest.raises(AppException) as e:
        validate_metric("assets", ["file_size_bytes"], [], [], COUNT)
    assert e.value.code == 42201


def test_validate_rejects_avg_without_measure():
    with pytest.raises(AppException):
        validate_metric("assets", ["status"], [], [], [{"aggregation": "avg", "field": None}])


def test_validate_rejects_unknown_filter_op():
    with pytest.raises(AppException):
        validate_metric("assets", ["status"],
                        [{"field": "status", "op": "contains", "value": "x"}], [], COUNT)


def test_validate_rejects_order_by_non_dimension():
    with pytest.raises(AppException):
        validate_metric("assets", ["status"], [], [{"field": "city", "dir": "asc"}], COUNT)


def test_validate_requires_at_least_one_measure():
    with pytest.raises(AppException):
        validate_metric("assets", ["status"], [], [], [])


def test_validate_rejects_duplicate_measures():
    with pytest.raises(AppException):
        validate_metric("assets", ["status"], [], [],
                        [{"aggregation": "avg", "field": "file_size_bytes"},
                         {"aggregation": "avg", "field": "file_size_bytes"}])


def test_build_count_by_status():
    sql, _ = build_query("assets", ["status"], [], [], COUNT)
    assert "count(*)" in sql
    assert 'AS "count"' in sql
    assert 'q."status"' in sql
    assert "GROUP BY" in sql


def test_build_avg_with_fixed_filter_parameterized():
    sql, params = build_query(
        "assets", ["uploader"],
        [{"field": "status", "op": "eq", "value": "approved"}],
        [{"field": "avg_file_size_bytes", "dir": "desc"}],
        [{"aggregation": "avg", "field": "file_size_bytes"}],
    )
    assert 'avg(q."file_size_bytes") AS "avg_file_size_bytes"' in sql
    assert "WHERE" in sql
    assert "approved" not in sql
    assert "approved" in params.values()
    assert 'ORDER BY "avg_file_size_bytes" desc' in sql


def test_build_multi_measure_produces_multiple_columns():
    sql, _ = build_query(
        "assets", ["uploader"], [], [],
        [{"aggregation": "count", "field": None},
         {"aggregation": "avg", "field": "file_size_bytes"}],
    )
    assert 'count(*) AS "count"' in sql
    assert 'avg(q."file_size_bytes") AS "avg_file_size_bytes"' in sql


def test_build_group_by_tags_uses_unnest():
    sql, _ = build_query("assets", ["tags"], [], [], COUNT)
    assert "unnest" in sql.lower()
    assert 'q."tags__u"' in sql


def test_build_in_filter_expands_params():
    sql, params = build_query(
        "assets", ["status"],
        [{"field": "platform", "op": "in", "value": ["抖音", "快手"]}], [], COUNT,
    )
    assert "IN (" in sql
    assert "抖音" in params.values()
    assert "快手" in params.values()


from datetime import datetime, timezone

from app.models import Asset
from app.services.query_builder import run_metric


def _seed(db):
    rows = [
        ("A1", "approved", "张三", "抖音", 100, 30, ["活动"]),
        ("A2", "approved", "张三", "抖音", 300, 50, ["活动", "教程"]),
        ("A3", "pending", "李四", "快手", 200, 10, ["短视频"]),
    ]
    for aid, st, up, pf, sz, du, tg in rows:
        db.add(Asset(asset_id=aid, title="t", uploader=up,
                     uploaded_at=datetime(2026, 5, 1, tzinfo=timezone.utc),
                     file_size_bytes=sz, status=st, tags=tg, city="上海",
                     platform=pf, duration_seconds=du))
    db.commit()


def test_run_count_by_status(db):
    _seed(db)
    out = run_metric(db.connection(), "assets", ["status"], [],
                     [{"field": "count", "dir": "desc"}], COUNT)
    assert out["columns"] == ["status", "count"]
    result = {r[0]: r[1] for r in out["rows"]}
    assert result == {"approved": 2, "pending": 1}


def test_run_avg_filesize_approved_by_uploader(db):
    _seed(db)
    out = run_metric(db.connection(), "assets", ["uploader"],
                     [{"field": "status", "op": "eq", "value": "approved"}], [],
                     [{"aggregation": "avg", "field": "file_size_bytes"}])
    result = {r[0]: r[1] for r in out["rows"]}
    assert result == {"张三": 200.0}  # (100+300)/2


def test_run_multi_measure_count_and_avg_by_uploader(db):
    _seed(db)
    out = run_metric(db.connection(), "assets", ["uploader"], [],
                     [{"field": "count", "dir": "desc"}],
                     [{"aggregation": "count", "field": None},
                      {"aggregation": "avg", "field": "file_size_bytes"}])
    assert out["columns"] == ["uploader", "count", "avg_file_size_bytes"]
    by_uploader = {r[0]: (r[1], r[2]) for r in out["rows"]}
    assert by_uploader["张三"] == (2, 200.0)
    assert by_uploader["李四"] == (1, 200.0)


def test_run_group_by_tags(db):
    _seed(db)
    out = run_metric(db.connection(), "assets", ["tags"], [], [], COUNT)
    result = {r[0]: r[1] for r in out["rows"]}
    assert result["活动"] == 2
    assert result["教程"] == 1
    assert result["短视频"] == 1
