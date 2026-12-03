"""Duration (P50) and SLA-risk models at ticket creation, compared row-by-row with the segment baseline.

- P50: HistGradientBoosting quantile regression on log1p(hours), valid closed requests only.
- SLA risk: P(duration > simulated SLA), SLA = train-window segment P90 (same back-off as the baseline).
  Censoring: an open ticket whose age at snapshot already exceeds the SLA is a known breach (label 1);
  open tickets younger than the SLA are unlabelled and dropped (horizon not observed).
Usage: python -m cityops.duration [--sample 1000000]
"""

import argparse
import json
from datetime import UTC, date, datetime
from functools import lru_cache
from pathlib import Path

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OrdinalEncoder

from cityops import config
from cityops.baselines import SEGMENT_CTES, SEGMENT_SELECT, segment_join
from cityops.metrics import MIN_SEGMENT_N, snapshot

MODEL_VERSION = "duration-hgb-v1"
FEATURES = config.DURATION_CAT + config.DURATION_NUM

ROWS_SQL = f"""
WITH {SEGMENT_CTES},
rows AS (
    SELECT f.*, {SEGMENT_SELECT} FROM features f {segment_join("f")}
    WHERE {{where}}
)
SELECT {", ".join(FEATURES)}, unique_key, y_log_duration, m AS seg_median, q AS seg_p90,
       CASE WHEN y_log_duration IS NOT NULL THEN (y_log_duration > q)::INT
            WHEN observed_open AND ln(1 + observed_hours) > q THEN 1 END AS y_exceed
FROM rows
"""


def load(con, start, end, train: tuple[date, date], sample: int | None = None, keys: list[str] | None = None):
    """Rows created in [start, end) (or the given keys) with segment stats from the train window."""
    params = {"train_start": train[0], "train_end": train[1], "min_n": MIN_SEGMENT_N}
    if keys is not None:
        where = "f.unique_key IN (SELECT unnest($keys))"
        params["keys"] = keys
    else:
        where = "f.created_local >= $start AND f.created_local < $end"
        params |= {"start": start, "end": end}
        if sample:  # deterministic hash sample, independent of thread count
            n = con.execute("SELECT count(*) FROM features WHERE created_local >= $s AND created_local < $e",
                            {"s": start, "e": end}).fetchone()[0]
            if n > sample:
                where += " AND hash(f.unique_key) % 1000000 < $keep"
                params["keep"] = int(1_000_000 * sample / n)
    df = con.execute(ROWS_SQL.format(where=where), params).df()
    df[config.DURATION_CAT] = df[config.DURATION_CAT].astype(object).where(df[config.DURATION_CAT].notna(), None)
    return df


def _pipeline(estimator):
    cat = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=np.nan, max_categories=250)
    pre = ColumnTransformer([("cat", cat, config.DURATION_CAT), ("num", "passthrough", config.DURATION_NUM)])
    estimator.set_params(categorical_features=[True] * len(config.DURATION_CAT) + [False] * len(config.DURATION_NUM))
    return make_pipeline(pre, estimator)


def train(df: pd.DataFrame) -> dict:
    reg_rows = df[df.y_log_duration.notna()]
    reg = _pipeline(HistGradientBoostingRegressor(loss="quantile", quantile=0.5, max_iter=300, random_state=42))
    reg.fit(reg_rows[FEATURES], reg_rows.y_log_duration)
    cls_rows = df[df.y_exceed.notna()]
    cls = _pipeline(HistGradientBoostingClassifier(max_iter=300, random_state=42))
    cls.fit(cls_rows[FEATURES], cls_rows.y_exceed.astype(int))
    # Segment exceedance rate from the train window = the SLA-risk baseline.
    rates = {k: cls_rows.groupby(list(k), dropna=False).y_exceed.mean().to_dict() for k in
             (("complaint_type", "agency", "borough"), ("complaint_type", "agency"), ("complaint_type",))}
    return {"reg": reg, "cls": cls, "rates": rates, "global_rate": float(cls_rows.y_exceed.mean()),
            "version": MODEL_VERSION}


def baseline_risk(model: dict, df: pd.DataFrame) -> np.ndarray:
    out = pd.Series(np.nan, index=df.index)
    for keys, table in model["rates"].items():
        idx = pd.MultiIndex.from_frame(df[list(keys)]) if len(keys) > 1 else df[keys[0]]
        out = out.fillna(pd.Series(idx.map(table), index=df.index))
    return out.fillna(model["global_rate"]).to_numpy(dtype=float)


def ece(y: np.ndarray, p: np.ndarray, bins: int = 10) -> float:
    idx = np.minimum((p * bins).astype(int), bins - 1)
    return float(sum(abs(y[idx == b].mean() - p[idx == b].mean()) * (idx == b).mean()
                     for b in range(bins) if (idx == b).any()))


def evaluate(model: dict, df: pd.DataFrame) -> dict:
    reg_rows = df[df.y_log_duration.notna()]
    p50 = model["reg"].predict(reg_rows[FEATURES])
    y = reg_rows.y_log_duration.to_numpy()
    cls_rows = df[df.y_exceed.notna()]
    yc = cls_rows.y_exceed.to_numpy(dtype=int)
    risk = model["cls"].predict_proba(cls_rows[FEATURES])[:, 1]
    base = baseline_risk(model, cls_rows)

    def per_borough(frame, err):
        return {str(b): round(float(err[(frame.borough == b).to_numpy()].mean()), 4)
                for b in frame.borough.dropna().unique()}

    return {
        "p50": {"n": len(y),
                "mae_log1p_hours": {"model": round(float(np.abs(y - p50).mean()), 4),
                                    "baseline": round(float(np.abs(y - reg_rows.seg_median).mean()), 4)},
                "median_abs_error_hours": {
                    "model": round(float(np.median(np.abs(np.expm1(y) - np.expm1(p50)))), 2),
                    "baseline": round(float(np.median(np.abs(np.expm1(y) - np.expm1(reg_rows.seg_median)))), 2)},
                "model_mae_by_borough": per_borough(reg_rows, np.abs(y - p50))},
        "sla_risk": {"n": len(yc), "positive_rate": round(float(yc.mean()), 4),
                     "brier": {"model": round(brier_score_loss(yc, risk), 4),
                               "baseline": round(brier_score_loss(yc, base), 4)},
                     "auc": {"model": round(roc_auc_score(yc, risk), 4),
                             "baseline": round(roc_auc_score(yc, base), 4)},
                     "ece": {"model": round(ece(yc, risk), 4), "baseline": round(ece(yc, base), 4)},
                     "model_brier_by_borough": per_borough(cls_rows, (risk - yc) ** 2)},
    }


@lru_cache(maxsize=4)
def _read_model(path: Path, mtime_ns: int, size: int) -> dict:
    return joblib.load(path)


def load_model(path: Path) -> dict:
    """Cached until the file changes, so a retrained model is picked up without restarting the API."""
    st = path.stat()
    return _read_model(path, st.st_mtime_ns, st.st_size)


def score(con, model: dict, keys: list[str]) -> dict[str, dict]:
    """Model estimates for historical requests, keyed by unique_key (features are precomputed, point-in-time).
    One query for all keys: the train-window segment statistics are the slow part (~2 s per call)."""
    df = load(con, None, None, model["train"], keys=keys)
    if df.empty:
        return {}
    p50 = np.expm1(model["reg"].predict(df[FEATURES]))
    risk = model["cls"].predict_proba(df[FEATURES])[:, 1]
    meta = {"model_version": model["version"], "train_window": [str(d) for d in model["train"]]}
    return {k: meta | {"p50_hours": round(float(p), 2), "simulated_sla_hours": round(float(np.expm1(q)), 2),
                       "sla_breach_probability": round(float(r), 4)}
            for k, p, q, r in zip(df.unique_key, p50, df.seg_p90, risk)}


def _window(text: str) -> tuple[date, date]:
    a, b = text.split(":")
    return date.fromisoformat(a), date.fromisoformat(b)


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="cityops.duration")
    p.add_argument("--train", type=_window, default=_window(":".join(config.SPLITS["train"])))
    p.add_argument("--validate", type=_window, default=_window(":".join(config.SPLITS["validate"])))
    p.add_argument("--test", type=_window, default=_window(":".join(config.SPLITS["test"])))
    p.add_argument("--sample", type=int, default=1_000_000, help="max rows per window (hash sample)")
    args = p.parse_args(argv)
    if not args.train[1] <= args.validate[0] <= args.validate[1] <= args.test[0]:
        raise SystemExit("windows must be chronological: train < validate < test")
    # Protocol: fit on train, check on validate; refit on train+validate (baseline too); test once.
    final_train = (args.train[0], args.validate[1])
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        model = train(load(con, *args.train, args.train, args.sample))
        validate_report = evaluate(model, load(con, *args.validate, args.train, args.sample))
        model = train(load(con, *final_train, final_train, args.sample)) | {"train": final_train}
        report = {
            "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "model": MODEL_VERSION, "snapshot": snapshot(con), "sample_per_window": args.sample,
            "features": FEATURES,
            "split": {k: [str(d) for d in getattr(args, k)] for k in ("train", "validate", "test")}
            | {"final_fit": [str(d) for d in final_train]},
            "validate": validate_report,
            "test": evaluate(model, load(con, *args.test, final_train, args.sample)),
        }
    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, config.MODELS_DIR / f"{MODEL_VERSION}.joblib")
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / "duration_eval.json").write_text(json.dumps(report, indent=2, default=str))
    t = report["test"]
    print("test P50 MAE(log1p h):", t["p50"]["mae_log1p_hours"])
    print("test SLA risk Brier:", t["sla_risk"]["brier"], "AUC:", t["sla_risk"]["auc"])


if __name__ == "__main__":
    main()
