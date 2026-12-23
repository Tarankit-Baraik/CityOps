import duckdb
from conftest import row, write_raw

from cityops.silver import build_silver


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


def test_problem_names_get_one_spelling_for_every_agency(tmp_path):
    names = {"a": ("HPD", "Heat/Hot Water"), "b": ("HPD", "HEAT/HOT WATER"), "c": ("HPD", "Plumbing"),
             "d": ("DOB", "Plumbing"), "e": ("HPD", "ELEVATOR"), "f": ("DOB", "Elevator"), "g": ("X", "Not In List")}
    write_raw(tmp_path / "raw", "m", [row(k, "2026-12-10T10:00:00.000", None, agency=a, ctype=t)
                                      for k, (a, t) in names.items()])
    info = build_silver(tmp_path / "raw", tmp_path / "db.duckdb")
    assert info["rows"] == len(names)
    with duckdb.connect(str(tmp_path / "db.duckdb")) as con:
        got = {k: v for k, *v in con.execute("SELECT unique_key, complaint_type, category FROM silver_requests"
                                             ).fetchall()}
        assert not con.execute("SELECT upper(complaint_type) FROM taxonomy GROUP BY 1 "
                               "HAVING count(DISTINCT complaint_type) > 1").fetchall()  # else rows would double
    assert got["a"] == got["b"] == ["HEAT/HOT WATER", "heat_hot_water"]
    assert got["c"][0] == got["d"][0] == "PLUMBING" and got["e"][0] == got["f"][0] == "Elevator"
    assert got["g"] == ["Not In List", "other"]


def test_hpd_details_go_back_to_capitals_and_others_stay(tmp_path):
    write_raw(tmp_path / "raw", "m", [
        row("a", "2026-12-10T10:00:00.000", None, agency="HPD", descriptor="Entire Building"),
        row("b", "2026-12-10T10:00:00.000", None, agency="NYPD", descriptor="Loud Music/Party")])
    build_silver(tmp_path / "raw", tmp_path / "db.duckdb")
    assert {k: v[4] for k, v in flags(tmp_path / "db.duckdb").items()} == {"a": "ENTIRE BUILDING", "b": "Loud Music/Party"}


def test_dedupe_keeps_latest_version(silver_db):
    assert flags(silver_db[0])["k1"][3] == "Closed"


def test_dst_duration_uses_utc(silver_db):
    assert flags(silver_db[0])["k8"][1] == 1.0


def test_missing_markers_become_null(silver_db):
    f = flags(silver_db[0])
    assert f["k5"][2] is None  # "Unspecified" borough
    assert f["k9"][4] is None  # "N/A" descriptor


def test_rebuild_is_idempotent(silver_db, tmp_path):
    db_path, info, _ = silver_db
    assert build_silver(tmp_path / "raw", db_path) == info
