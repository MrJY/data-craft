def _create_metric(client):
    payload = {"name": "各审核状态素材数量", "source_dataset": "assets",
               "measures": [{"aggregation": "count", "field": None}], "dimensions": ["status"],
               "order_by": [{"field": "count", "dir": "desc"}]}
    return client.post("/api/v1/metrics", json=payload).json()["data"]["id"]


def test_create_task_pending(client):
    cid = _create_metric(client)
    r = client.post("/api/v1/tasks", json={"metric_config_id": cid, "task_type": "query"})
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "pending"


def test_create_task_unknown_metric_404(client):
    r = client.post("/api/v1/tasks", json={"metric_config_id": 9999})
    assert r.status_code == 404


def test_get_task_not_found_404(client):
    r = client.get("/api/v1/tasks/9999")
    assert r.status_code == 404


def test_list_tasks_filter_by_status(client):
    cid = _create_metric(client)
    client.post("/api/v1/tasks", json={"metric_config_id": cid})
    r = client.get("/api/v1/tasks?status=pending")
    assert r.json()["data"]["total"] == 1
