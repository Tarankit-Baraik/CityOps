import duckdb
import numpy as np
import pandas as pd

from cityops import anomaly


def series(n_weeks=60, spike_week=50, spike=40, seed=0):
    rng = np.random.default_rng(seed)
    weeks = pd.date_range("2024-01-01", periods=n_weeks, freq="7D")
    counts = rng.poisson(20, n_weeks).astype(float)
    counts[spike_week] += spike
    return pd.DataFrame({"community_board": "01 BRONX", "borough": "BRONX", "category": "noise", "week": weeks,
                         "requests": counts, "unique_requests": counts})


def test_spike_gets_high_z_and_uses_only_past_weeks():
    s = anomaly.score(series())
    assert s.z_ewma.iloc[50] > 4 and s.z_ewma.iloc[:50].max() < 4
    # changing a later week must not change an earlier score
    later = series()
    later.loc[55, "unique_requests"] += 500
    assert anomaly.score(later).z_ewma.iloc[50] == s.z_ewma.iloc[50]


def test_spike_eval_reports_recall_for_both_methods():
    df = pd.concat([series(seed=i).assign(community_board=f"{i:02d} BRONX") for i in range(20)], ignore_index=True)
    df.loc[df.index % 60 == 50, ["unique_requests", "requests"]] -= 40  # remove the built-in spike
    r = anomaly.spike_eval(df, "2024-03-01", n=20, ks=(6,))
    assert r["injected"] == 20  # one per series
    assert r["recall"]["k=6"]["z_ewma"] > 0.8 and 0 <= r["recall"]["k=6"]["z_simple"] <= 1


def test_weekly_grid_and_duplicates(silver_db):
    with duckdb.connect(str(silver_db[0]), read_only=True) as con:
        con.execute("CREATE TEMP TABLE x AS SELECT 1")  # read-only connection still answers queries
        w = anomaly.weekly(con)
    assert (w.requests >= w.unique_requests).all()
    assert (w.groupby(["community_board", "category"]).size().nunique()) == 1  # full grid per series
