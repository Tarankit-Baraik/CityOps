"""Duplicates and unusual weekly increases per community board x category.

Duplicate: same problem type within ~11 m (lat/lon rounded to 4 dp) and 3 days of an earlier request.
Anomaly: weekly non-duplicate count far above an EWMA expectation built from earlier weeks only.
Evaluated by spike injection: recall at a fixed false-alarm rate, against a trailing 8-week z-score.
Counts are complaint counts, not problem counts (reporting rates differ by area).
Usage: python -m cityops.anomaly
"""

import json
from datetime import UTC, datetime

import duckdb
import numpy as np
import pandas as pd

from cityops import config

DUP_DAYS = 3
MIN_COUNT = 10  # ignore flags on tiny series
FAR = 0.01  # false-alarm rate at which recall is reported
EWMA_SPAN = 8

WEEKLY_SQL = f"""
WITH d AS (
    SELECT community_board, borough, category, created_local,
           CASE WHEN latitude IS NOT NULL AND longitude IS NOT NULL THEN
               lag(created_local) OVER (PARTITION BY complaint_type, round(latitude, 4), round(longitude, 4)
                                        ORDER BY created_local) END AS prev
    FROM silver_requests WHERE community_board IS NOT NULL
)
SELECT community_board, any_value(borough) AS borough, category,
       CAST(date_trunc('week', created_local) AS DATE) AS week,
       count(*) AS requests,
       count(*) FILTER (WHERE prev IS NULL OR created_local > prev + INTERVAL {DUP_DAYS} DAY) AS unique_requests
FROM d GROUP BY community_board, category, week
"""


def weekly(con) -> pd.DataFrame:
    df = con.execute(WEEKLY_SQL).df()
    df["week"] = pd.to_datetime(df.week)
    # complete the weekly grid so quiet weeks count as zero, not missing
    weeks = pd.date_range(df.week.min(), df.week.max(), freq="7D")
    keys = df[["community_board", "category"]].drop_duplicates()
    grid = keys.merge(pd.DataFrame({"week": weeks}), how="cross")
    out = grid.merge(df, on=["community_board", "category", "week"], how="left")
    out["borough"] = out.groupby("community_board").borough.transform("first")
    out[["requests", "unique_requests"]] = out[["requests", "unique_requests"]].fillna(0)
    return out.sort_values(["community_board", "category", "week"]).reset_index(drop=True)


def score(df: pd.DataFrame, col: str = "unique_requests") -> pd.DataFrame:
    """z-scores from earlier weeks only (shift(1)): EWMA method and trailing-8-week baseline."""
    g = df.groupby(["community_board", "category"])[col]
    prev = g.shift(1)
    keys = [df.community_board, df.category]
    ew_mean = prev.groupby(keys).transform(lambda s: s.ewm(span=EWMA_SPAN, min_periods=4).mean())
    ew_std = prev.groupby(keys).transform(lambda s: s.ewm(span=EWMA_SPAN, min_periods=4).std())
    roll_mean = prev.groupby(keys).transform(lambda s: s.rolling(8, min_periods=4).mean())
    roll_std = prev.groupby(keys).transform(lambda s: s.rolling(8, min_periods=4).std())
    x = df[col]
    out = df.assign(expected=ew_mean,
                    z_ewma=(x - ew_mean) / np.maximum.reduce([ew_std.fillna(0), np.sqrt(ew_mean.clip(lower=0)),
                                                              np.ones(len(df))]),
                    z_simple=(x - roll_mean) / np.maximum(roll_std.fillna(0), 1.0))
    return out


def spike_eval(df: pd.DataFrame, start: str, n: int = 2000, ks: tuple[float, ...] = (4, 8, 16),
               seed: int = 42) -> dict:
    """Inject +k*scale spikes into random (series, week) points; recall at the threshold giving FAR on clean points."""
    rng = np.random.default_rng(seed)
    base = score(df)
    eligible = base.index[(base.week >= start) & base.expected.notna() & (base.expected >= 1)]
    # one spike per series at most: a spike inflates that series' later baseline and would mask another
    pick = base.loc[eligible].groupby(["community_board", "category"]).sample(1, random_state=seed).index
    idx = rng.choice(pick, size=min(n, len(pick)), replace=False)
    clean = base.loc[eligible.difference(idx)]
    scale = np.maximum(np.sqrt(base.loc[idx, "expected"]), 1.0)
    thresholds = {m: float(np.nanquantile(clean[m], 1 - FAR)) for m in ("z_ewma", "z_simple")}
    result = {"injected": len(idx), "far": FAR, "spike_size": "k x max(sqrt(expected), 1)",
              "threshold": {m: round(t, 3) for m, t in thresholds.items()}, "recall": {}}
    for k in ks:
        spiked = df.copy()
        spiked.loc[idx, "unique_requests"] += np.round(k * scale).to_numpy()
        z = score(spiked).loc[idx]
        result["recall"][f"k={k:g}"] = {m: round(float((z[m] > t).mean()), 4) for m, t in thresholds.items()}
    return result


def flags(scored: pd.DataFrame, threshold: float) -> pd.DataFrame:
    hit = scored[(scored.z_ewma > threshold) & (scored.unique_requests >= MIN_COUNT)]
    return hit[["week", "community_board", "borough", "category", "requests", "unique_requests", "expected", "z_ewma"]]


def main() -> None:
    start = config.SPLITS["test"][0]
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        df = weekly(con)
        snap = json.loads(con.execute("SELECT info FROM snapshot_info").fetchone()[0])
    scored = score(df)
    spikes = spike_eval(df, start)
    found = flags(scored, spikes["threshold"]["z_ewma"])
    recent = found[found.week >= start]
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "snapshot": snap,
        "duplicate_share": round(float(1 - df.unique_requests.sum() / df.requests.sum()), 4),
        "spike_injection": spikes,
        "alerts_since_test_start": len(recent),
        "alert_rate_by_borough": (recent.groupby("borough").size() /
                                  scored[scored.week >= start].groupby("borough").size()).round(5).dropna().to_dict(),
    }
    with duckdb.connect(str(config.DB_PATH)) as con:
        con.register("found", found)
        con.execute("CREATE OR REPLACE TABLE anomalies AS SELECT * FROM found")
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / "anomaly_eval.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
