import runpy
from datetime import date

import duckdb
import numpy as np
import pandas as pd

from cityops import config, duration
from cityops.features import build_features


def synthetic(n=3000, seed=0):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({c: None for c in config.DURATION_CAT}, index=range(n))
    df["complaint_type"] = rng.choice(["A", "B"], n)
    df["agency"] = "X"
    df["borough"] = rng.choice(["BK", "QN"], n)
    for c in config.DURATION_NUM:
        df[c] = rng.integers(0, 24, n)
    hours = np.where(df.complaint_type == "A", 100, 5) * (1 + df.hour / 24) * rng.uniform(0.8, 1.2, n)
    df["y_log_duration"] = np.log1p(hours)
    df["seg_median"] = np.median(df.y_log_duration)  # deliberately weak baseline
    df["seg_p90"] = np.log1p(120)
    df["y_exceed"] = (hours > 120).astype(float)
    return df


def test_model_learns_and_beats_weak_baseline():
    model = duration.train(synthetic())
    report = duration.evaluate(model, synthetic(seed=1))
    assert report["p50"]["mae_log1p_hours"]["model"] < report["p50"]["mae_log1p_hours"]["baseline"]
    assert report["sla_risk"]["auc"]["model"] > 0.8
    assert set(model["reg"][0].feature_names_in_) == set(duration.FEATURES)


def test_score_batches_keys_and_matches_single(silver_db):
    build_features(silver_db[0])
    model = duration.train(synthetic()) | {"train": (date(2022, 1, 1), date(2023, 1, 1))}
    with duckdb.connect(str(silver_db[0]), read_only=True) as con:
        batch = duration.score(con, model, ["k1", "k4", "missing"])
        single = duration.score(con, model, ["k4"])
    assert set(batch) == {"k1", "k4"} and batch["k4"] == single["k4"]  # unknown keys are skipped, not errors
    assert 0 <= batch["k1"]["sla_breach_probability"] <= 1


def test_ece_perfect_and_bad():
    assert duration.ece(np.array([0, 1]), np.array([0.0, 1.0])) == 0
    assert duration.ece(np.array([0, 0]), np.array([0.95, 0.95])) > 0.9


def test_load_labels_censored_rows(silver_db):
    build_features(silver_db[0])
    with duckdb.connect(str(silver_db[0]), read_only=True) as con:
        df = duration.load(con, date(2022, 1, 1), date(2023, 1, 1), (date(2022, 1, 1), date(2023, 1, 1)))
    rows = df.set_index("unique_key")
    assert rows.loc["k5", "y_exceed"] == 1  # still open years later: a known SLA breach
    assert pd.isna(rows.loc["k3", "y_exceed"]) and pd.isna(rows.loc["k3", "y_log_duration"])  # negative
    assert pd.isna(rows.loc["b0", "y_log_duration"])  # date_only closures are not hour-level targets


def test_as_of_hides_closures_recorded_after_the_cutoff(silver_db):
    build_features(silver_db[0])
    as_of = runpy.run_path("evals/run_extra.py")["as_of"]
    with as_of(silver_db[0], date(2022, 3, 1)) as con:  # k1 opens 1 March, so nothing is censored yet
        assert con.execute("SELECT count(*) FROM features WHERE observed_open AND unique_key != 'k5'").fetchone()[0] == 0
    with as_of(silver_db[0], date(2022, 5, 3)) as con:
        rows = dict(con.execute("SELECT unique_key, observed_hours FROM features WHERE observed_open").fetchall())
        assert rows["b0"] == 15  # opened 2 May 09:00, closed 4 May: at the cutoff it is open and 15 hours old
        assert "k1" not in rows and "t1" not in rows  # closed before the cutoff; opened after it
        assert con.execute("SELECT duration_quality FROM silver_requests WHERE unique_key = 'b0'").fetchone()[0] == "open"
