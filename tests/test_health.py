def test_health_endpoint_reports_local_database(client, app):
    app.config["CELERY_TASK_ALWAYS_EAGER"] = True
    response = client.get("/api/health")
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["database"] == "ok"
    assert payload["redis"] == "not required (local mode)"
