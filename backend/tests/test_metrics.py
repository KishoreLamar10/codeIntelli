async def test_metrics_endpoint_exposes_prometheus_format(app_client):
    # Generate at least one request for the instrumentator to have counted.
    await app_client.get("/health")

    resp = await app_client.get("/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]
    assert "http_requests_total" in resp.text
