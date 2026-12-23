import duckdb
from conftest import row, write_raw

from cityops import config
from cityops.features import build_features
from cityops.silver import build_silver

BASE = [
    row("a1", "2022-01-01T10:00:00.000", "2022-01-01T12:00:00.000"),
    row("a2", "2022-01-01T11:00:00.000", "2022-01-03T09:00:00.000"),
    row("a4", "2022-01-01T11:00:00.000", "2022-01-02T10:00:00.000"),
    row("a3", "2022-01-01T13:00:00.000", None),
    row("a5", "2022-01-20T09:00:00.000", "2022-01-20T10:00:00.000"),
    row("a6", "2022-02-15T09:00:00.000", "2022-02-15T10:00:00.000"),
]


def features_for(tmp_path, rows):
    raw = tmp_path / "raw"
    write_raw(raw, "month=2022-01", rows)
    db = tmp_path / "f.duckdb"
    build_silver(raw, db)
    build_features(db)
    with duckdb.connect(str(db), read_only=True) as con:
        return {k: (b, v) for k, b, v in con.execute(
            "SELECT unique_key, backlog_30d_agency_borough, volume_7d_type_board FROM features").fetchall()}


def test_backlog_and_volume_use_only_strictly_earlier_events(tmp_path):
    f = features_for(tmp_path, BASE)
    assert f["a1"] == (0, 0)
    assert f["a2"] == (1, 1) and f["a4"] == (1, 1)  # same-timestamp ticket is not "earlier"
    assert f["a3"] == (2, 3)  # a1 closed at 12:00; a2, a4 open
    assert f["a5"] == (1, 0)  # only a3 still open; nothing in the previous 7 days
    assert f["a6"] == (0, 0)  # a3 is still open but older than 30 days: dropped from the backlog


def test_later_rows_do_not_change_earlier_features(tmp_path):
    later = row("z9", "2022-01-25T09:00:00.000", "2022-01-25T10:00:00.000")
    (tmp_path / "x").mkdir()
    (tmp_path / "y").mkdir()
    without = features_for(tmp_path / "x", BASE)
    with_later = features_for(tmp_path / "y", [*BASE, later])
    assert all(with_later[k] == v for k, v in without.items())


def test_own_outcome_does_not_change_own_features(tmp_path):
    (tmp_path / "x").mkdir()
    (tmp_path / "y").mkdir()
    still_open = [row("a2", "2022-01-01T11:00:00.000", None) if r["unique_key"] == "a2" else r for r in BASE]
    assert features_for(tmp_path / "x", BASE)["a2"] == features_for(tmp_path / "y", still_open)["a2"]


def test_feature_lists_exclude_targets_and_post_intake_fields():
    feats = set(config.DURATION_CAT + config.DURATION_NUM)
    assert not feats & config.FORBIDDEN_FEATURES
    assert not any(f.startswith(("y_", "observed_")) for f in feats)
