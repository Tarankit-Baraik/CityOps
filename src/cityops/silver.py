"""Build the silver table in DuckDB from immutable raw Parquet.

Latest :updated_at per unique_key wins; missing markers become NULL; problem names get one
spelling; timestamps get a UTC copy
(DST-safe durations); every row gets a duration_quality flag. Full rebuild = idempotent.
Usage: python -m cityops.silver
"""

import hashlib
import json
import logging
from importlib.resources import files as package_files
from pathlib import Path

import duckdb

from cityops import config

log = logging.getLogger("cityops.silver")

SILVER_SQL = """
CREATE OR REPLACE TEMP MACRO na(x) AS
    CASE WHEN x IS NULL OR trim(x) IN ('', 'N/A', 'NA', 'Unspecified', 'UNSPECIFIED') THEN NULL ELSE trim(x) END;
CREATE OR REPLACE TEMP MACRO to_utc(ts) AS timezone('UTC', timezone('America/New_York', ts));

CREATE OR REPLACE TABLE silver_requests AS
WITH latest AS (
    SELECT * FROM read_parquet($raw_files, union_by_name = true)
    QUALIFY row_number() OVER (PARTITION BY unique_key ORDER BY ":updated_at" DESC) = 1
),
typed AS (
    SELECT
        unique_key,
        CAST(created_date AS TIMESTAMP) AS created_local,
        CAST(na(closed_date) AS TIMESTAMP) AS closed_local,
        to_utc(CAST(created_date AS TIMESTAMP)) AS created_utc,
        to_utc(CAST(na(closed_date) AS TIMESTAMP)) AS closed_utc,
        timezone('UTC', CAST(":updated_at" AS TIMESTAMPTZ)) AS updated_at,
        na(agency) AS agency,
        na(complaint_type) AS complaint_type,
        na(descriptor) AS descriptor,
        na(descriptor_2) AS descriptor_2,
        na(location_type) AS location_type,
        na(incident_zip) AS incident_zip,
        upper(na(borough)) AS borough,
        na(community_board) AS community_board,
        na(council_district) AS council_district,
        na(police_precinct) AS police_precinct,
        upper(na(open_data_channel_type)) AS channel,
        na(status) AS status,
        TRY_CAST(latitude AS DOUBLE) AS latitude,
        TRY_CAST(longitude AS DOUBLE) AS longitude
    FROM latest
    WHERE created_date IS NOT NULL
),
-- Agencies that record most closures at exactly 00:00 store a date, not a time (DOB ~89%).
precision AS (
    SELECT agency, avg((CAST(closed_local AS TIME) = TIME '00:00:00')::INT) >= 0.5 AS date_only_agency
    FROM typed WHERE closed_local IS NOT NULL GROUP BY agency
),
-- One spelling per problem name: HPD switched from HEAT/HOT WATER to Heat/Hot Water in December 2026. HPD details
-- changed too and go back to capitals; other agencies keep theirs, which the saved duration model knows.
-- Matched on the name alone, never the agency: the agency is what routing predicts.
names AS (SELECT DISTINCT complaint_type AS name FROM taxonomy)
SELECT
    t.* REPLACE (coalesce(n.name, t.complaint_type) AS complaint_type,
                 CASE WHEN t.agency = 'HPD' THEN upper(t.descriptor) ELSE t.descriptor END AS descriptor),
    coalesce(x.category, 'other') AS category,
    date_diff('second', created_utc, closed_utc) / 3600.0 AS duration_hours,
    CASE
        WHEN closed_utc IS NULL THEN 'open'
        WHEN closed_utc < created_utc THEN 'negative'
        WHEN closed_utc = created_utc THEN 'zero'
        WHEN year(closed_local) < 2020 OR closed_utc > (SELECT max(updated_at) FROM typed) THEN 'sentinel'
        WHEN CAST(closed_local AS TIME) = TIME '00:00:00' AND p.date_only_agency THEN 'date_only'
        WHEN CAST(closed_local AS TIME) = TIME '00:00:00' THEN 'midnight_bulk'
        ELSE 'valid'
    END AS duration_quality,
    CAST(created_local AS TIME) = TIME '00:00:00' AS created_midnight
FROM typed t
LEFT JOIN precision p USING (agency)
LEFT JOIN names n ON upper(n.name) = upper(t.complaint_type)
LEFT JOIN taxonomy x ON x.agency = t.agency AND upper(x.complaint_type) = upper(t.complaint_type);
"""


def build_silver(raw_dir: Path = config.RAW_DIR, db_path: Path = config.DB_PATH) -> dict:
    parts = sorted(raw_dir.glob("**/part.parquet"))
    manifests = [json.loads((p.parent / "manifest.json").read_text()) for p in parts
                 if (p.parent / "manifest.json").exists()]
    if not parts or len(manifests) != len(parts):
        raise FileNotFoundError(f"need raw part.parquet files with manifests under {raw_dir}")
    snapshot_id = hashlib.sha256("".join(sorted(m["sha256"] for m in manifests)).encode()).hexdigest()[:12]
    taxonomy = str(package_files("cityops") / "taxonomy.csv")
    raw_files = [str(p) for p in parts]

    db_path.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(str(db_path)) as con:
        con.execute("CREATE OR REPLACE TABLE taxonomy AS SELECT * FROM read_csv($t, header = true, all_varchar = true)",
                    {"t": taxonomy})
        con.execute(SILVER_SQL, {"raw_files": raw_files})
        raw_keys = con.execute("SELECT count(DISTINCT unique_key) FROM read_parquet($f, union_by_name = true) "
                               "WHERE created_date IS NOT NULL", {"f": raw_files}).fetchone()[0]
        stats = con.execute("""
            SELECT count(*), min(created_local), max(created_local), max(updated_at),
                   count(*) FILTER (WHERE category = 'other')
            FROM silver_requests""").fetchone()
        if stats[0] != raw_keys:  # fail fast: dedupe must keep exactly one row per key
            raise RuntimeError(f"silver rows {stats[0]} != distinct raw keys {raw_keys}")
        info = {
            "snapshot_id": snapshot_id,
            "rows": stats[0],
            "min_created": str(stats[1]),
            "max_created": str(stats[2]),
            "max_updated_at": str(stats[3]),
            "unmapped_category_rows": stats[4],
            "raw_files": len(parts),
            "raw_rows": sum(m["rows"] for m in manifests),
        }
        con.execute("CREATE OR REPLACE TABLE snapshot_info AS SELECT CAST($i AS JSON) AS info",
                    {"i": json.dumps(info)})
    return info


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    print(json.dumps(build_silver(), indent=2))


if __name__ == "__main__":
    main()
