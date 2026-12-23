"""Baselines on a chronological split. Every later model must beat these numbers.

routing-majority-v2: most frequent agency per (complaint_type, detail) in the train window; the whole complaint_type
    when the detail has too little history.
duration-segment-median-v1: median log-duration per (complaint_type, agency, borough) with back-off.
Duration metrics are conditional on valid closed requests (open tickets are right-censored).
Usage: python -m cityops.baselines [--train 2022-01-01:2024-01-01] [--test 2025-01-01:2026-01-01]
"""

import argparse
import json
from datetime import UTC, date, datetime
from pathlib import Path

import duckdb

from cityops import config
from cityops.metrics import MIN_SEGMENT_N, ROUTING_MODEL, snapshot


def prf(confusion: dict[tuple[str, str], int]) -> dict:
    """Per-class precision/recall/F1 and macro-F1 from (true, pred) -> count."""
    labels = sorted({t for t, _ in confusion} | {p for _, p in confusion})
    per_class = {}
    for label in labels:
        tp = confusion.get((label, label), 0)
        fp = sum(n for (t, p), n in confusion.items() if p == label and t != label)
        fn = sum(n for (t, p), n in confusion.items() if t == label and p != label)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        per_class[label] = {"precision": round(precision, 4), "recall": round(recall, 4),
                            "f1": round(f1, 4), "support": tp + fn}
    total = sum(confusion.values())
    correct = sum(n for (t, p), n in confusion.items() if t == p)
    return {"macro_f1": round(sum(c["f1"] for c in per_class.values()) / len(labels), 4) if labels else 0.0,
            "accuracy": round(correct / total, 4) if total else 0.0, "n": total, "per_class": per_class}


ROUTING_SQL = f"""
WITH tr AS (
    SELECT complaint_type, upper(descriptor) AS detail, agency, count(*) AS n FROM silver_requests
    WHERE created_local >= $train_start AND created_local < $train_end AND agency IS NOT NULL
    GROUP BY ALL
),
-- one level per (problem type, detail) with enough history, plus detail = NULL for the whole problem type
levels AS (
    SELECT complaint_type, detail, agency, n FROM tr WHERE detail IS NOT NULL
    QUALIFY sum(n) OVER (PARTITION BY complaint_type, detail) >= {MIN_SEGMENT_N}
    UNION ALL
    SELECT complaint_type, NULL, agency, sum(n) FROM tr GROUP BY complaint_type, agency
),
ranked AS (SELECT *, row_number() OVER (PARTITION BY complaint_type, detail ORDER BY n DESC, agency) AS rk FROM levels),
fallback AS (SELECT agency FROM tr GROUP BY agency ORDER BY sum(n) DESC, agency LIMIT 1),
known AS (SELECT DISTINCT complaint_type, detail FROM levels WHERE detail IS NOT NULL),
te AS (
    SELECT s.complaint_type, known.detail, s.agency FROM silver_requests s
    LEFT JOIN known ON known.complaint_type = s.complaint_type AND known.detail = upper(s.descriptor)
    WHERE s.created_local >= $test_start AND s.created_local < $test_end AND s.agency IS NOT NULL
)
SELECT te.agency AS y_true, coalesce(top.agency, (SELECT agency FROM fallback)) AS y_pred,
       coalesce(hit.rk <= 3, FALSE) AS in_top3, top.agency IS NULL AS unseen_type, count(*) AS n
FROM te
LEFT JOIN ranked top ON top.complaint_type = te.complaint_type AND top.detail IS NOT DISTINCT FROM te.detail
                    AND top.rk = 1
LEFT JOIN ranked hit ON hit.complaint_type = te.complaint_type AND hit.detail IS NOT DISTINCT FROM te.detail
                    AND hit.agency = te.agency
GROUP BY ALL
"""

# Train-window segment medians/P90s of log1p(hours) with back-off; shared with duration.py for paired eval.
SEGMENT_CTES = """
tr AS (
    SELECT complaint_type, agency, borough, ln(1 + duration_hours) AS y FROM silver_requests
    WHERE duration_quality = 'valid' AND created_local >= $train_start AND created_local < $train_end
),
s3 AS (SELECT complaint_type, agency, borough, median(y) AS m, quantile_cont(y, 0.9) AS q
       FROM tr GROUP BY ALL HAVING count(*) >= $min_n),
s2 AS (SELECT complaint_type, agency, median(y) AS m, quantile_cont(y, 0.9) AS q
       FROM tr GROUP BY ALL HAVING count(*) >= $min_n),
s1 AS (SELECT complaint_type, median(y) AS m, quantile_cont(y, 0.9) AS q
       FROM tr GROUP BY ALL HAVING count(*) >= $min_n),
g AS (SELECT median(y) AS m, quantile_cont(y, 0.9) AS q FROM tr)
"""
SEGMENT_SELECT = "coalesce(s3.m, s2.m, s1.m, g.m) AS m, coalesce(s3.q, s2.q, s1.q, g.q) AS q"


def segment_join(alias: str) -> str:
    return f"""
    LEFT JOIN s3 ON s3.complaint_type = {alias}.complaint_type AND s3.agency = {alias}.agency
                AND s3.borough = {alias}.borough
    LEFT JOIN s2 ON s2.complaint_type = {alias}.complaint_type AND s2.agency = {alias}.agency
    LEFT JOIN s1 ON s1.complaint_type = {alias}.complaint_type
    CROSS JOIN g"""


DURATION_SQL = f"""
WITH {SEGMENT_CTES},
te AS (
    SELECT complaint_type, agency, borough, ln(1 + duration_hours) AS y FROM silver_requests
    WHERE duration_quality = 'valid' AND created_local >= $test_start AND created_local < $test_end
),
pred AS (SELECT te.borough, te.y, {SEGMENT_SELECT} FROM te {segment_join("te")})"""
DURATION_SQL += """
SELECT {group} count(*) AS n,
       round(avg(abs(y - m)), 4) AS mae_log1p_hours,
       round(median(abs(exp(y) - exp(m))), 2) AS median_abs_error_hours,
       round(avg((y <= q)::INT), 4) AS p90_coverage
FROM pred {group_by}
"""


def evaluate(con, train: tuple[str, str], test: tuple[str, str]) -> dict:
    d = [date.fromisoformat(x) for x in (*train, *test)]
    if not d[0] < d[1] <= d[2] < d[3]:
        raise ValueError("windows must be non-empty and train must end before test starts")
    params = {"train_start": d[0], "train_end": d[1], "test_start": d[2], "test_end": d[3]}

    rows = con.execute(ROUTING_SQL, params).fetchall()
    confusion: dict[tuple[str, str], int] = {}
    for y_true, y_pred, _, _, n in rows:
        confusion[(y_true, y_pred)] = confusion.get((y_true, y_pred), 0) + n
    total = sum(r[4] for r in rows)
    routing = prf(confusion)
    routing["top3_accuracy"] = round(sum(r[4] for r in rows if r[2]) / total, 4) if total else 0.0
    routing["unseen_type_share"] = round(sum(r[4] for r in rows if r[3]) / total, 4) if total else 0.0
    routing["top_confusions"] = [{"true": t, "pred": p, "n": n} for (t, p), n in
                                 sorted(confusion.items(), key=lambda kv: -kv[1]) if t != p][:15]

    dparams = params | {"min_n": MIN_SEGMENT_N}
    overall = con.execute(DURATION_SQL.format(group="", group_by=""), dparams).fetchone()
    by_borough = con.execute(DURATION_SQL.format(group="borough,", group_by="GROUP BY borough ORDER BY n DESC"),
                             dparams).fetchall()
    open_share = con.execute("""
        SELECT round(avg((duration_quality = 'open')::INT), 4) FROM silver_requests
        WHERE created_local >= $test_start AND created_local < $test_end""",
        {"test_start": d[2], "test_end": d[3]}).fetchone()[0]
    cols = ["n", "mae_log1p_hours", "median_abs_error_hours", "p90_coverage"]
    duration = dict(zip(cols, overall)) | {
        "test_open_share_excluded": open_share,
        "by_borough": [dict(zip(["borough", *cols], r)) for r in by_borough],
        "note": "Conditional on valid closed requests; open tickets are right-censored and excluded.",
    }
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "snapshot": snapshot(con),
        "split": {"train": list(train), "test": list(test)},
        "routing": {"model": ROUTING_MODEL, "target": "agency", "features": config.ROUTING_FEATURES}
        | routing,
        "duration": {"model": "duration-segment-median-v1", "target": "log1p(duration_hours)",
                     "segment": config.DURATION_SEGMENT} | duration,
    }


def _window(text: str) -> tuple[str, str]:
    start, end = text.split(":")
    return str(date.fromisoformat(start)), str(date.fromisoformat(end))


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="cityops.baselines")
    p.add_argument("--train", type=_window, default=config.SPLITS["train"], help="START:END (end exclusive)")
    p.add_argument("--test", type=_window, default=config.SPLITS["test"], help="START:END (end exclusive)")
    p.add_argument("--out", type=Path, default=config.REPORTS_DIR / "baseline_eval.json")
    args = p.parse_args(argv)
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        report = evaluate(con, args.train, args.test)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, default=str))
    r, d = report["routing"], report["duration"]
    print(f"routing  macro-F1={r['macro_f1']} accuracy={r['accuracy']} top3={r['top3_accuracy']} n={r['n']}")
    print(f"duration MAE(log1p h)={d['mae_log1p_hours']} medAE={d['median_abs_error_hours']}h "
          f"P90 coverage={d['p90_coverage']} n={d['n']}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
