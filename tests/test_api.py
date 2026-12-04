from fastapi.testclient import TestClient

from cityops.api import app

client = TestClient(app)


def test_health_and_snapshot(silver_db):
    assert client.get("/health").json() == {"status": "ok", "database": True}
    assert client.get("/api/v1/data/snapshot").json()["rows"] == silver_db[2]


def test_volume_and_bad_group_by(silver_db):
    r = client.get("/api/v1/analytics/volume", params={"group_by": ["agency", "month"]})
    assert r.status_code == 200 and r.json()[0]["requests"] > 0
    assert client.get("/api/v1/analytics/volume", params={"group_by": "secret_column"}).status_code == 422
    assert client.get("/api/v1/analytics/volume", params={"limit": 999999}).status_code == 422


def test_triage_and_duration_estimate(silver_db):
    t = client.post("/api/v1/requests/triage", json={"complaint_type": "Illegal Parking"}).json()
    assert t["recommendations"][0]["agency"] == "NYPD" and t["model_version"] == "routing-majority-v1"
    unknown = client.post("/api/v1/requests/triage", json={"complaint_type": "Nope"}).json()
    assert unknown["needs_human_triage"] and unknown["recommendations"] == []
    assert client.post("/api/v1/requests/triage", json={"complaint_type": ""}).status_code == 422
    d = client.post("/api/v1/requests/duration-estimate", json={"complaint_type": "Illegal Parking"}).json()
    assert d["simulated_sla"]["label"] == "Simulated SLA (assumption)" and d["published_target"] is None


def test_missing_db_and_report(tmp_path, monkeypatch):
    from cityops import config

    monkeypatch.setattr(config, "DB_PATH", tmp_path / "none.duckdb")
    monkeypatch.setattr(config, "REPORTS_DIR", tmp_path)
    assert client.get("/api/v1/data/quality").status_code == 503
    assert client.get("/api/v1/evaluation/summary").status_code == 404


def test_hotspots_404_until_anomaly_table_exists(silver_db):
    import duckdb

    assert client.get("/api/v1/analytics/hotspots").status_code == 404
    with duckdb.connect(str(silver_db[0])) as con:
        con.execute("CREATE TABLE anomalies AS SELECT DATE '2025-01-06' AS week, '01 BRONX' AS community_board, "
                    "'noise' AS category, 50 AS unique_requests, 12.0::DOUBLE AS expected, 6.1::DOUBLE AS z_ewma")
    r = client.get("/api/v1/analytics/hotspots", params={"limit": 5})
    assert r.status_code == 200 and r.json()[0]["z_ewma"] == 6.1


def test_web_files_are_revalidated():
    r = client.get("/app.js")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    assert "cache-control" not in client.get("/api/v1/evaluation/summary").headers


def test_grid_counts_cells_and_drops_bad_points(silver_db):
    import duckdb

    with duckdb.connect(str(silver_db[0])) as con:
        con.execute("UPDATE silver_requests SET latitude = 40.7001, longitude = -73.9501")
        con.execute("UPDATE silver_requests SET latitude = 0, longitude = 0 WHERE unique_key = 'k1'")
    body = client.get("/api/v1/analytics/grid").json()
    assert len(body["cells"]) == 1 and body["cells"][0]["requests"] == silver_db[2] - 1
    assert client.get("/api/v1/analytics/grid", params={"category": "nope"}).json()["cells"] == []
