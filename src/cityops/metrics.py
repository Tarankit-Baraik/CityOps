"""Metric layer: the only way the API (and later the assistant) reads analytics.

Every function takes allow-listed names and binds values as parameters. No caller-supplied SQL.
"""

import json
from datetime import date, datetime

import duckdb

GROUPS = {
    "agency": "agency",
    "borough": "borough",
    "category": "category",
    "complaint_type": "complaint_type",
    "community_board": "community_board",
    "channel": "channel",
    "duration_quality": "duration_quality",
    "day": "CAST(date_trunc('day', created_local) AS DATE)",
    "week": "CAST(date_trunc('week', created_local) AS DATE)",
    "month": "CAST(date_trunc('month', created_local) AS DATE)",
}
FILTERS = ("agency", "borough", "category", "complaint_type", "community_board")
AREAS = ("borough", "community_board", "council_district", "police_precinct")
MAX_ROWS = 5000
MIN_SEGMENT_N = 30  # below this a benchmark backs off to a coarser segment
TRIAGE_CONFIDENCE = 0.8  # top share below this -> needs human triage
ROUTING_MODEL = "routing-majority-v2"
DURATION_MODEL = "duration-segment-quantiles-v1"


def _rows(cur: duckdb.DuckDBPyConnection) -> list[dict]:
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _filters(start, end, filters: dict) -> tuple[str, dict]:
    clauses, params = ["TRUE"], {}
    if start:
        clauses.append("created_local >= $start")
        params["start"] = start
    if end:
        clauses.append("created_local < $end")
        params["end"] = end
    for name, value in filters.items():
        if name not in FILTERS:
            raise ValueError(f"unknown filter {name!r}; allowed: {FILTERS}")
        if value is not None:
            clauses.append(f"upper({name}) = upper(${name})")  # NYC changes the letter case of names
            params[name] = value
    return " AND ".join(clauses), params


def _as_of(con, as_of) -> datetime:
    return as_of or con.execute("SELECT max(created_local) FROM silver_requests").fetchone()[0]


def snapshot(con) -> dict:
    return json.loads(con.execute("SELECT info FROM snapshot_info").fetchone()[0])


def volume(con, group_by: list[str], start: date | None = None, end: date | None = None,
           limit: int = 1000, **filters) -> list[dict]:
    if not group_by or any(g not in GROUPS for g in group_by):
        raise ValueError(f"group_by must be a non-empty subset of {sorted(GROUPS)}")
    where, params = _filters(start, end, filters)
    select = ", ".join(f"{GROUPS[g]} AS {g}" for g in group_by)
    params["limit"] = max(1, min(limit, MAX_ROWS))
    return _rows(con.execute(
        f"SELECT {select}, count(*) AS requests FROM silver_requests WHERE {where} "
        f"GROUP BY ALL ORDER BY requests DESC LIMIT $limit", params))


def quality_report(con) -> list[dict]:
    """Duration-quality flag rates per agency (share of rows)."""
    return _rows(con.execute("""
        SELECT agency, count(*) AS requests,
               round(avg((duration_quality = 'valid')::INT), 4) AS valid,
               round(avg((duration_quality = 'open')::INT), 4) AS open,
               round(avg((duration_quality = 'negative')::INT), 4) AS negative,
               round(avg((duration_quality = 'zero')::INT), 4) AS zero,
               round(avg((duration_quality = 'midnight_bulk')::INT), 4) AS midnight_bulk,
               round(avg((duration_quality = 'date_only')::INT), 4) AS date_only,
               round(avg((duration_quality = 'sentinel')::INT), 4) AS sentinel,
               round(avg(created_midnight::INT), 4) AS created_midnight
        FROM silver_requests GROUP BY agency ORDER BY requests DESC"""))


def unresolved_by_area(con, area: str = "community_board", as_of: datetime | None = None,
                       category: str | None = None, limit: int = 100) -> list[dict]:
    """Point-in-time backlog: created before as_of and not closed by as_of."""
    if area not in AREAS:
        raise ValueError(f"area must be one of {AREAS}")
    params = {"as_of": _as_of(con, as_of), "category": category, "limit": max(1, min(limit, MAX_ROWS))}
    return _rows(con.execute(f"""
        SELECT {area} AS area, count(*) AS unresolved,
               round(median(date_diff('hour', created_local, $as_of)) / 24.0, 1) AS median_age_days
        FROM silver_requests
        WHERE created_local <= $as_of AND (closed_local IS NULL OR closed_local > $as_of)
          AND ($category IS NULL OR category = $category)
        GROUP BY ALL ORDER BY unresolved DESC LIMIT $limit""", params))


def agency_resolution_stats(con, start: date | None = None, end: date | None = None) -> list[dict]:
    where, params = _filters(start, end, {})
    return _rows(con.execute(f"""
        SELECT agency, count(*) AS requests,
               count(*) FILTER (WHERE duration_quality = 'valid') AS valid_closed,
               round(quantile_cont(duration_hours, 0.5) FILTER (WHERE duration_quality = 'valid'), 1) AS p50_hours,
               round(quantile_cont(duration_hours, 0.9) FILTER (WHERE duration_quality = 'valid'), 1) AS p90_hours
        FROM silver_requests WHERE {where} GROUP BY agency ORDER BY requests DESC""", params))


def benchmark(con, complaint_type: str, agency: str | None = None, borough: str | None = None,
              as_of: datetime | None = None, months: int = 12) -> dict:
    """Historical benchmark: P50/P75/P90 of valid durations in the trailing window, with segment back-off."""
    as_of = _as_of(con, as_of)
    levels = [("complaint_type", "agency", "borough"), ("complaint_type", "agency"), ("complaint_type",)]
    values = {"complaint_type": complaint_type, "agency": agency, "borough": borough}
    for level in levels:
        if any(values[k] is None for k in level):
            continue
        where = " AND ".join(f"upper({k}) = upper(${k})" for k in level)
        params = {k: values[k] for k in level} | {"as_of": as_of, "months": months}
        n, p50, p75, p90 = con.execute(f"""
            SELECT count(*), quantile_cont(duration_hours, 0.5), quantile_cont(duration_hours, 0.75),
                   quantile_cont(duration_hours, 0.9)
            FROM silver_requests
            WHERE {where} AND duration_quality = 'valid'
              AND created_local < $as_of AND created_local >= $as_of - to_months($months)""", params).fetchone()
        if n >= MIN_SEGMENT_N:
            return {"label": "Historical benchmark", "segment": {k: values[k] for k in level}, "n": n,
                    "p50_hours": round(p50, 2), "p75_hours": round(p75, 2), "p90_hours": round(p90, 2),
                    "window_end": str(as_of), "window_months": months, "model_version": DURATION_MODEL}
    return {"label": "Historical benchmark", "segment": None, "n": 0,
            "reason": f"fewer than {MIN_SEGMENT_N} valid closed requests in every segment "
                      "(agencies that record only closure dates are flagged date_only; see /api/v1/data/quality)"}


def open_past_sla(con, area: str = "borough", limit: int = 10) -> list[dict]:
    """Requests still open at snapshot end whose age exceeds the simulated SLA (segment P90, trailing 12 months)."""
    if area not in AREAS:
        raise ValueError(f"area must be one of {AREAS}")
    return _rows(con.execute(f"""
        WITH snap AS (SELECT max(created_local) AS t FROM silver_requests),
        p90 AS (
            SELECT complaint_type, agency, quantile_cont(duration_hours, 0.9) AS q
            FROM silver_requests, snap
            WHERE duration_quality = 'valid' AND created_local >= snap.t - INTERVAL 12 MONTH
            GROUP BY complaint_type, agency HAVING count(*) >= {MIN_SEGMENT_N}
        )
        SELECT s.{area} AS area, count(*) AS open_past_sla,
               round(median(date_diff('hour', s.created_local, snap.t)) / 24.0, 1) AS median_age_days
        FROM silver_requests s JOIN p90 USING (complaint_type, agency) CROSS JOIN snap
        WHERE s.duration_quality = 'open' AND date_diff('second', s.created_local, snap.t) / 3600.0 > p90.q
        GROUP BY ALL ORDER BY open_past_sla DESC LIMIT $limit""", {"limit": max(1, min(limit, MAX_ROWS))}))


# ~1 km square cells at NYC's latitude (1° lat ≈ 111 km, 1° lon ≈ 84 km at 40.7°N); NYC bounding box.
GRID_DLAT, GRID_DLON = 0.009, 0.0119
GRID_BOX = (40.45, 40.95, -74.30, -73.65)  # lat min/max, lon min/max: drops (0, 0) and other bad points
GRID_MIN_N = 10  # cells with fewer requests are suppressed (privacy, noise)


def grid(con, start: date | None = None, end: date | None = None, category: str | None = None) -> list[dict]:
    """Request counts per ~1 km square cell: cell index (i, j), centre, count and the busiest category."""
    where, params = _filters(start, end, {"category": category})
    params |= {"dlat": GRID_DLAT, "dlon": GRID_DLON, "min_n": GRID_MIN_N, "la0": GRID_BOX[0], "la1": GRID_BOX[1],
               "lo0": GRID_BOX[2], "lo1": GRID_BOX[3]}
    return _rows(con.execute(f"""
        WITH c AS (
            SELECT floor(latitude / $dlat)::INT AS i, floor(longitude / $dlon)::INT AS j, category, count(*) AS n
            FROM silver_requests
            WHERE {where} AND latitude BETWEEN $la0 AND $la1 AND longitude BETWEEN $lo0 AND $lo1
            GROUP BY ALL)
        SELECT i, j, round((i + 0.5) * $dlat, 5) AS lat, round((j + 0.5) * $dlon, 5) AS lon,
               sum(n)::BIGINT AS requests, arg_max(category, n) AS top_category
        FROM c GROUP BY i, j HAVING sum(n) >= $min_n ORDER BY requests DESC""", params))


def hotspots(con, limit: int = 50) -> list[dict]:
    """Latest unusual weekly increases (precomputed by `python -m cityops.anomaly`)."""
    if not con.execute("SELECT count(*) FROM information_schema.tables WHERE table_name = 'anomalies'").fetchone()[0]:
        raise LookupError("no anomaly table; run `python -m cityops.anomaly`")
    return _rows(con.execute("SELECT * FROM anomalies ORDER BY week DESC, z_ewma DESC LIMIT $limit",
                             {"limit": max(1, min(limit, MAX_ROWS))}))


def intake(con, unique_key: str | None = None, day: date | None = None, limit: int = 1,
           skip: list[str] | None = None) -> list[dict]:
    """Intake-time view of historical requests (no agency, status or closure: those are outcomes).
    `skip`: keys to leave out (already-imported tickets), so a repeat import moves on to the next requests."""
    return _rows(con.execute("""
        SELECT unique_key, complaint_type, descriptor, borough, community_board, channel, created_local
        FROM silver_requests
        WHERE ($key IS NULL OR unique_key = $key)
          AND ($day IS NULL OR created_local >= CAST($day AS DATE)
               AND created_local < CAST($day AS DATE) + INTERVAL 1 DAY)
          AND NOT list_contains($skip, unique_key)
        ORDER BY created_local, unique_key LIMIT $limit""",
        {"key": unique_key, "day": day, "limit": max(1, min(limit, 500)), "skip": skip or []}))


def route(con, complaint_type: str, as_of: datetime | None = None, months: int = 12, k: int = 3,
          descriptor: str | None = None) -> dict:
    """Routing baseline: historical agency shares for this problem type in the trailing window. The detail, when it
    has enough history, separates names that agencies share (HPD and DOB both use "Elevator")."""
    as_of = _as_of(con, as_of)
    for detail in (descriptor, None):
        recs = _rows(con.execute("""
            SELECT agency, count(*) AS n, round(count(*) / sum(count(*)) OVER (), 4) AS share
            FROM silver_requests
            WHERE upper(complaint_type) = upper($ct) AND agency IS NOT NULL
              AND ($detail IS NULL OR upper(descriptor) = upper($detail))
              AND created_local < $as_of AND created_local >= $as_of - to_months($months)
            GROUP BY agency ORDER BY n DESC, agency LIMIT $k""",
            {"ct": complaint_type, "detail": detail, "as_of": as_of, "months": months, "k": max(1, min(k, 10))}))
        if detail is None or sum(r["n"] for r in recs) >= MIN_SEGMENT_N:
            break
    top = recs[0]["share"] if recs else 0.0
    return {"recommendations": recs, "needs_human_triage": top < TRIAGE_CONFIDENCE,
            "confidence_threshold": TRIAGE_CONFIDENCE, "model_version": ROUTING_MODEL,
            "window_end": str(as_of), "window_months": months}
