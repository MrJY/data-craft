def test_mcp_manifest_exposes_submit_tool(client):
    r = client.get("/api/v1/ai/mcp")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["tools"][0]["name"] == "submit_sql_query_task"
    assert "assets" in data["datasets"]


def test_submit_ai_sql_task_returns_task_without_result(client):
    r = client.post("/api/v1/ai/mcp/submit-sql-query-task", json={
        "requirement": "统计各审核状态素材数量",
        "sql": "SELECT status, count(*) AS value FROM assets GROUP BY status",
    })
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["task_type"] == "ai_sql"
    assert data["metric_config_id"] is None
    assert data["task_name"] == "统计各审核状态素材数量"
    assert data["status"] == "pending"
    assert data["result"] is None


def test_submit_ai_sql_task_rejects_write_sql(client):
    r = client.post("/api/v1/ai/mcp/submit-sql-query-task", json={
        "requirement": "删除素材",
        "sql": "DELETE FROM assets",
    })
    assert r.status_code == 422
    assert r.json()["code"] == 42201


def test_ai_chat_asks_when_requirement_is_unclear(client, monkeypatch):
    import app.api.ai as ai_api

    monkeypatch.setattr(ai_api, "ask_llm_for_query_decision", lambda **_: {
        "action": "ask",
        "message": "请确认要查询的上传人姓名。",
    })

    r = client.post("/api/v1/ai/chat", json={
        "messages": [{"role": "user", "content": "查询某人的素材数量"}],
        "api_key": "test-key",
    })
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["action"] == "ask"
    assert data["task"] is None


def test_ai_chat_rejects_unsupported_metric(client, monkeypatch):
    import app.api.ai as ai_api

    monkeypatch.setattr(ai_api, "ask_llm_for_query_decision", lambda **_: {
        "action": "reject",
        "message": "当前数据结构没有点赞数字段，无法查询点赞数。",
    })

    r = client.post("/api/v1/ai/chat", json={
        "messages": [{"role": "user", "content": "查询张三视频的点赞数"}],
        "api_key": "test-key",
    })
    data = r.json()["data"]
    assert data["action"] == "reject"
    assert data["task"] is None


def test_ai_chat_creates_task_without_returning_result(client, monkeypatch):
    import app.api.ai as ai_api

    monkeypatch.setattr(ai_api, "ask_llm_for_query_decision", lambda **_: {
        "action": "submit",
        "message": "可以查询，已为你提交后台任务。",
        "summary": "按审核状态统计素材数量",
        "sql": "SELECT status, count(*) AS value FROM assets GROUP BY status",
    })

    r = client.post("/api/v1/ai/chat", json={
        "messages": [{"role": "user", "content": "统计各审核状态素材数量"}],
        "api_key": "test-key",
    })
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["action"] == "submit"
    assert data["task"]["task_type"] == "ai_sql"
    assert data["task"]["task_name"] == "按审核状态统计素材数量"
    assert data["task"]["result"] is None
