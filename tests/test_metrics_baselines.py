from datetime import datetime

import duckdb
import pytest
from sklearn.metrics import f1_score

from cityops import config, metrics
from cityops.baselines import evaluate, prf


@pytest.fixture
def con(silver_db):
    with duckdb.connect(str(silver_db[0]), read_only=True) as c:
        yield c


def test_volume_rejects_unknown_group_and_filter(con):
    with pytest.raises(ValueError):
        metrics.volume(con, ["agency; DROP TABLE silver_requests"])
    with pytest.raises(ValueError):
        metrics.volume(con, ["agency"], **{"1=1 OR agency": "x"})


def test_volume_counts(con):
    out = {r["agency"]: r["requests"] for r in metrics.volume(con, ["agency"])}
    assert out["DEP"] == 2 and out["HPD"] == 1


def test_route_flags_boundary_case_for_human(con):
    as_of = datetime(2022, 6, 1)
    parking = metrics.route(con, "Illegal Parking", as_of=as_of)
    assert parking["recommendations"][0]["agency"] == "NYPD" and not parking["needs_human_triage"]
    noise = metrics.route(con, "Noise", as_of=as_of)
    assert noise["needs_human_triage"]  # 4/6 NYPD < 0.8 threshold


def test_benchmark_backs_off_and_reports_label(con):
    b = metrics.benchmark(con, "Illegal Parking", "NYPD", "QUEENS", as_of=datetime(2022, 6, 1))
    assert b["label"] == "Historical benchmark"
    assert b["segment"] == {"complaint_type": "Illegal Parking", "agency": "NYPD"}
    assert b["p50_hours"] <= b["p90_hours"]


def test_unresolved_is_point_in_time(con):
    rows = metrics.unresolved_by_area(con, "borough", as_of=datetime(2022, 3, 3))
    assert sum(r["unresolved"] for r in rows) >= 1


def test_prf_matches_sklearn():
    y_true = ["a", "a", "b", "c", "c", "c"]
    y_pred = ["a", "b", "b", "c", "a", "c"]
    conf = {}
    for t, p in zip(y_true, y_pred):
        conf[(t, p)] = conf.get((t, p), 0) + 1
    assert prf(conf)["macro_f1"] == round(f1_score(y_true, y_pred, average="macro"), 4)


def test_baseline_evaluation_on_temporal_split(con):
    report = evaluate(con, ("2022-01-01", "2023-01-01"), ("2023-01-01", "2024-01-01"))
    r = report["routing"]
    assert r["n"] == 10 and r["accuracy"] == 0.9
    assert {"true": "DOT", "pred": "NYPD", "n": 1} in r["top_confusions"]
    assert report["duration"]["n"] == 10


def test_evaluate_rejects_overlapping_windows(con):
    with pytest.raises(ValueError):
        evaluate(con, ("2022-01-01", "2024-01-01"), ("2023-01-01", "2025-01-01"))


def test_no_forbidden_features():
    assert not set(config.ROUTING_FEATURES + config.DURATION_SEGMENT) & config.FORBIDDEN_FEATURES
    assert "agency" not in config.ROUTING_FEATURES  # agency is the routing target
