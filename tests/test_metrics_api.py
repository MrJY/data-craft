def _valid_payload(name="各审核状态素材数量"):
    return {
        "name": name,
        "description": "demo",
        "source_dataset": "assets",
        "measures": [{"aggregation": "count", "field": None}],
        "dimensions": ["status"],
        "filters": [],
        "order_by": [{"field": "count", "dir": "desc"}],
    }


def test_request_validation_uses_unified_envelope(client):
    # 缺少必填字段 name → FastAPI 请求校验 422，应走统一信封而非 {detail:[...]}
    r = client.post("/api/v1/metrics", json={})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == 40001
    assert "data" in body and body["data"] is None
    assert isinstance(body["message"], str)


def test_create_metric_ok(client):
    r = client.post("/api/v1/metrics", json=_valid_payload())
    assert r.status_code == 200
    body = r.json()
    assert body["code"] == 0
    assert body["data"]["enabled"] is True


def test_create_invalid_config_returns_422(client):
    bad = _valid_payload("bad")
    bad["dimensions"] = ["file_size_bytes"]
    r = client.post("/api/v1/metrics", json=bad)
    assert r.status_code == 422
    assert r.json()["code"] == 42201


def test_duplicate_name_returns_409(client):
    client.post("/api/v1/metrics", json=_valid_payload())
    r = client.post("/api/v1/metrics", json=_valid_payload())
    assert r.status_code == 409
    assert r.json()["code"] == 40901


def test_list_with_filter_and_pagination(client):
    client.post("/api/v1/metrics", json=_valid_payload("m1"))
    client.post("/api/v1/metrics", json=_valid_payload("m2"))
    r = client.get("/api/v1/metrics?page=1&page_size=1&keyword=m")
    body = r.json()["data"]
    assert body["total"] == 2
    assert len(body["items"]) == 1


def test_disable_then_list_enabled_false(client):
    cid = client.post("/api/v1/metrics", json=_valid_payload()).json()["data"]["id"]
    client.patch(f"/api/v1/metrics/{cid}/status", json={"enabled": False})
    r = client.get("/api/v1/metrics?enabled=false")
    assert r.json()["data"]["total"] == 1
