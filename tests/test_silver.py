import duckdb


def flags(db_path):
    with duckdb.connect(str(db_path), read_only=True) as con:
        return {k: (q, h, b, s, d) for k, q, h, b, s, d in con.execute(
            "SELECT unique_key, duration_quality, duration_hours, borough, status, descriptor FROM silver_requests"
        ).fetchall()}


def test_row_count_is_distinct_keys(silver_db):
    _, info, n_rows = silver_db
    assert info["rows"] == n_rows  # k1 appears twice in raw, once in silver
    assert info["raw_rows"] == n_rows + 1


def test_quality_flags(silver_db):
    f = flags(silver_db[0])
    assert f["k1"][0] == "valid" and f["k1"][1] == 2.0
    assert f["k3"][0] == "negative"
    assert f["k4"][0] == "zero"
    assert f["k5"][0] == "open"
    assert f["k6"][0] == "midnight_bulk"
    assert f["k7"][0] == "sentinel"


def test_date_only_agency_is_not_midnight_bulk(silver_db):
    f = flags(silver_db[0])
    assert f["b0"][0] == "date_only"
    assert f["k6"][0] == "midnight_bulk"  # NYPD mostly records times, so its midnight closure is suspect


def test_taxonomy_keys_unique_and_join(silver_db):
    from importlib.resources import files

    with duckdb.connect() as con:
        dupes = con.execute("SELECT agency, upper(complaint_type) k, count(*) FROM read_csv($p, header=true) "
                            "GROUP BY ALL HAVING count(*) > 1",
                            {"p": str(files("cityops") / "taxonomy.csv")}).fetchall()
    assert dupes == []
    with duckdb.connect(str(silver_db[0]), read_only=True) as con:
        cats = dict(con.execute("SELECT unique_key, category FROM silver_requests WHERE unique_key IN ('k1','b0','k3')"
                                ).fetchall())
    assert cats == {"k1": "parking", "b0": "buildings", "k3": "heat_hot_water"}


def test_dedupe_keeps_latest_version(silver_db):
    assert flags(silver_db[0])["k1"][3] == "Closed"


def test_dst_duration_uses_utc(silver_db):
    assert flags(silver_db[0])["k8"][1] == 1.0


def test_missing_markers_become_null(silver_db):
    f = flags(silver_db[0])
    assert f["k5"][2] is None  # "Unspecified" borough
    assert f["k9"][4] is None  # "N/A" descriptor


def test_rebuild_is_idempotent(silver_db, tmp_path):
    from cityops.silver import build_silver

    db_path, info, _ = silver_db
    assert build_silver(tmp_path / "raw", db_path) == info
