import json

import duckdb

from cityops import export_demo


def test_demo_export_is_aggregates_only(silver_db):
    with duckdb.connect(str(silver_db[0]), read_only=True) as con:
        data = export_demo.build(con)
    text = json.dumps(data, default=str)
    assert {"snapshot", "monthly", "quality", "briefing", "reports"} <= set(data)
    assert data["monthly"] and {"month", "category", "requests"} == set(data["monthly"][0])
    for leak in ("unique_key", "latitude", "longitude", "incident_zip", '"k1"'):
        assert leak not in text  # no request-level fields or keys
