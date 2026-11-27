"""Point-in-time features at ticket creation, plus targets kept in y_* / observed_* columns.

backlog_30d_agency_borough: requests of the same agency x borough opened in the last 30 days and still open
    just before created_utc (running sum of +1 at creation / -1 at min(closure, creation + 30 days) over
    events strictly earlier). The 30-day cap stops never-closed tickets from piling up into a time trend.
volume_7d_type_board: requests of the same problem x community board created in the previous 7 days.
Usage: python -m cityops.features   (after cityops.silver)
"""

import duckdb

from cityops import config

FEATURES_SQL = """
CREATE OR REPLACE TABLE features AS
WITH ev AS (
    SELECT agency, coalesce(borough, '?') AS borough, created_utc AS t, 1 AS d
    FROM silver_requests WHERE agency IS NOT NULL
    UNION ALL
    SELECT agency, coalesce(borough, '?'),
           CASE WHEN closed_utc IS NOT NULL AND duration_quality NOT IN ('negative', 'sentinel')
                THEN least(closed_utc, created_utc + INTERVAL 30 DAY)
                ELSE created_utc + INTERVAL 30 DAY END,
           -1
    FROM silver_requests WHERE agency IS NOT NULL
),
curve AS (
    SELECT agency, borough, t,
           sum(sum(d)) OVER (PARTITION BY agency, borough ORDER BY t ROWS UNBOUNDED PRECEDING) AS open_after
    FROM ev GROUP BY agency, borough, t
),
base AS (
    SELECT *, coalesce(borough, '?') AS borough_key FROM silver_requests
),
snap AS (SELECT max(created_utc) AS now_utc FROM silver_requests)
SELECT
    b.unique_key, b.created_local,
    b.complaint_type, b.descriptor, b.location_type, b.agency, b.borough, b.community_board, b.channel,
    hour(b.created_local) AS hour, isodow(b.created_local) AS weekday, month(b.created_local) AS month,
    -- shortcut: the first 30 days of ingested data have a partial backlog (earlier tickets unseen);
    -- ingest one extra month before the train window if that warm-up matters.
    coalesce(c.open_after, 0) AS backlog_30d_agency_borough,
    count(*) OVER (PARTITION BY b.complaint_type, b.community_board ORDER BY b.created_local
                   RANGE BETWEEN INTERVAL 7 DAYS PRECEDING AND INTERVAL 1 MICROSECOND PRECEDING)
        AS volume_7d_type_board,
    b.duration_quality,
    CASE WHEN b.duration_quality = 'valid' THEN ln(1 + b.duration_hours) END AS y_log_duration,
    b.duration_quality = 'open' AS observed_open,
    CASE WHEN b.duration_quality = 'open' THEN date_diff('second', b.created_utc, s.now_utc) / 3600.0
         ELSE b.duration_hours END AS observed_hours
FROM base b
ASOF LEFT JOIN curve c ON c.agency = b.agency AND c.borough = b.borough_key AND b.created_utc > c.t
CROSS JOIN snap s
"""


def build_features(db_path=config.DB_PATH) -> int:
    with duckdb.connect(str(db_path)) as con:
        con.execute(FEATURES_SQL)
        n, silver = con.execute("SELECT (SELECT count(*) FROM features), (SELECT count(*) FROM silver_requests)"
                                ).fetchone()
    if n != silver:
        raise RuntimeError(f"features rows {n} != silver rows {silver}")
    return n


def main() -> None:
    print(f"features: {build_features()} rows")


if __name__ == "__main__":
    main()
