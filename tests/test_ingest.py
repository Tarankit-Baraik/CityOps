import csv
import io
import json

import httpx
import pyarrow.parquet as pq
import pytest

from cityops import config, ingest

ROWS = [{"unique_key": str(k), "created_date": f"2025-01-0{k}T10:00:00.000", ":updated_at": "2026-11-26T00:00:00.000Z"}
        for k in (1, 2, 3)]


def fake_api(count=3, fields=config.EXPECTED_FIELDS, fail_first=0):
    calls = {"csv": 0, "fail": fail_first}

    def handler(request: httpx.Request) -> httpx.Response:
        if calls["fail"]:
            calls["fail"] -= 1
            return httpx.Response(429)
        p = request.url.params
        if request.url.path.endswith("/views/erm2-nwe9.json"):
            return httpx.Response(200, json={"columns": [{"fieldName": f} for f in fields]})
        if request.url.path.endswith(".json"):
            return httpx.Response(200, json=[{"count": str(count)}])
        calls["csv"] += 1
        offset, limit = int(p["$offset"]), int(p["$limit"])
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=config.SELECT_FIELDS)
        w.writeheader()
        w.writerows(ROWS[offset:offset + limit])
        return httpx.Response(200, text=buf.getvalue())

    return ingest.make_client(httpx.MockTransport(handler)), calls


@pytest.fixture(autouse=True)
def small_pages(monkeypatch):
    monkeypatch.setattr(config, "PAGE_SIZE", 2)
    monkeypatch.setattr(ingest, "BACKOFF_SECONDS", 0)


def test_month_pages_reconciles_and_resumes(tmp_path):
    client, calls = fake_api()
    m = ingest.fetch_month(client, "2025-01", tmp_path)
    assert m["rows"] == 3 and calls["csv"] == 2
    assert pq.read_table(tmp_path / "month=2025-01" / "part.parquet").num_rows == 3
    ingest.fetch_month(client, "2025-01", tmp_path)  # manifest exists -> skipped
    assert calls["csv"] == 2


def test_count_mismatch_writes_nothing(tmp_path):
    client, _ = fake_api(count=5)
    with pytest.raises(ingest.IngestError, match="count"):
        ingest.fetch_month(client, "2025-01", tmp_path)
    assert not (tmp_path / "month=2025-01" / "manifest.json").exists()


def test_schema_drift_aborts():
    client, _ = fake_api(fields=config.EXPECTED_FIELDS - {"agency"})
    with pytest.raises(ingest.IngestError, match="agency"):
        ingest.check_schema(client)


def test_retries_on_429(tmp_path):
    client, _ = fake_api(fail_first=2)
    assert ingest.fetch_month(client, "2025-01", tmp_path)["rows"] == 3


def test_bad_month_rejected_before_query(tmp_path):
    client, calls = fake_api()
    with pytest.raises(ValueError):
        ingest.fetch_month(client, "2025-01' OR '1'='1", tmp_path)
    assert calls["csv"] == 0


def test_update_uses_watermark(tmp_path):
    client, _ = fake_api()
    ingest.fetch_month(client, "2025-01", tmp_path)
    m = ingest.fetch_updates(client, tmp_path)
    assert m["since"] == "2026-11-26T00:00:00.000" and m["rows"] == 3
    assert json.loads((next((tmp_path / "updates").iterdir()) / "manifest.json").read_text())["kind"] == "update"
