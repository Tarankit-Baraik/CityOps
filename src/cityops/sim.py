"""Replay simulator: feed a historical month as live tickets and compare queue policies.

Assumptions (copied into every report):
- Each agency works at a constant hourly rate = its closures in the month / hours x capacity factor.
- Simulated resolution time = queue wait until a slot takes the ticket (field work is not modelled).
- SLA = simulated SLA (train-window segment P90), not an official target.
- A P1 (hazard) breach weighs config.HAZARD_WEIGHT, any other breach weighs 1.
It shows policy effects under these assumptions, not real-world results.
Usage: python -m cityops.sim --month 2025-03 [--capacity-factors 1.0,0.95]
"""

import argparse
import heapq
import json
import math
from datetime import UTC, date, datetime

import duckdb
import numpy as np
import pandas as pd

from cityops import config, duration, priority
from cityops.metrics import snapshot

ASSUMPTIONS = [
    ("Agency capacity per hour = closures in the 3 months ending with the simulated month / hours x capacity factor "
     "(constant all day)."),
    "Simulated resolution time = queue wait only; field work time is not modelled.",
    "SLA = segment P90 from the train window (simulated, not an official target).",
    f"Severity weight: P1 breach = {config.HAZARD_WEIGHT}, other breaches = 1.",
    "Results show policy effects under these assumptions, not real-world outcomes.",
]

# Each policy orders the queue by a key: smallest first.
POLICIES = {
    "fifo": lambda d: (d.created_h, d.created_h),
    "tiered": lambda d: (d["rank"], d.created_h),
    "deadline": lambda d: (d.created_h + d.sla_hours, d.created_h),
}


def simulate(df: pd.DataFrame, capacity: dict[str, float], policy: str) -> np.ndarray:
    """Return finish time (hours from window start) per row of df; NaN if the agency has no capacity."""
    k1, k2 = (np.asarray(k, dtype=float) for k in POLICIES[policy](df))
    finish = np.full(len(df), np.nan)
    for agency, rows in df.groupby("agency", sort=False).indices.items():
        cap = capacity.get(agency, 0.0)
        if cap <= 0:
            continue
        rows = rows[np.argsort(df.created_h.to_numpy()[rows], kind="stable")]
        created = df.created_h.to_numpy()[rows]
        heap, pos, credit, hour = [], 0, 0.0, math.floor(created[0])
        while pos < len(rows) or heap:
            hour_end = hour + 1
            while pos < len(rows) and created[pos] < hour_end:
                r = rows[pos]
                heapq.heappush(heap, (k1[r], k2[r], r))
                pos += 1
            credit += cap
            while credit >= 1 and heap:
                finish[heapq.heappop(heap)[2]] = hour_end
                credit -= 1
            if not heap:
                credit = min(credit, 1.0)  # idle slots cannot be banked
                if pos < len(rows):
                    hour_end = max(hour_end, math.floor(created[pos]))
            hour = hour_end
    return finish


def score(df: pd.DataFrame, finish: np.ndarray) -> dict:
    wait = finish - df.created_h.to_numpy()
    unprocessed = np.isnan(finish)
    breach = unprocessed | (wait > df.sla_hours.to_numpy())
    weight = df.weight.to_numpy()
    return {
        "breach_rate": round(float(breach.mean()), 4),
        "weighted_breaches_per_1000": round(float(1000 * (weight * breach).sum() / len(df)), 1),
        "breach_rate_by_tier": {t: round(float(breach[(df.tier == t).to_numpy()].mean()), 4)
                                for t in sorted(df.tier.unique())},
        "median_wait_hours": round(float(np.nanmedian(wait)), 2),
        "p90_wait_hours": round(float(np.nanquantile(wait, 0.9)), 2),
        "unprocessed": int(unprocessed.sum()),
    }


def load_month(con, month: str, model: dict) -> tuple[pd.DataFrame, dict[str, float]]:
    start = date.fromisoformat(f"{month}-01")
    end = date(start.year + start.month // 12, start.month % 12 + 1, 1)

    scored = duration.load(con, start, end, model["train"])
    scored["risk"] = model["cls"].predict_proba(scored[duration.FEATURES])[:, 1]
    scored["sla_hours"] = np.expm1(scored.seg_p90)
    has_anomalies = con.execute(
        "SELECT count(*) FROM information_schema.tables WHERE table_name = 'anomalies'").fetchone()[0]
    hotspot_sql = """EXISTS (SELECT 1 FROM anomalies a WHERE a.community_board = s.community_board
        AND a.category = s.category AND a.week >= date_trunc('week', s.created_local) - INTERVAL 14 DAY
        AND a.week < date_trunc('week', s.created_local))""" if has_anomalies else "FALSE"
    tickets = con.execute(f"""
        SELECT unique_key, agency, complaint_type, category,
               date_diff('second', CAST($s AS TIMESTAMP), created_local) / 3600.0 AS created_h,
               {hotspot_sql} AS hotspot
        FROM silver_requests s
        WHERE created_local >= $s AND created_local < $e AND agency IS NOT NULL""", {"s": start, "e": end}).df()
    df = tickets.merge(scored[["unique_key", "risk", "sla_hours"]], on="unique_key", how="inner")
    tiers = [priority.tier(t, r, h) for t, r, h in zip(df.complaint_type, df.risk, df.hotspot)]
    df["tier"] = [t["tier"] for t in tiers]
    df["rank"] = df.tier.map(priority.RANK)
    df["weight"] = np.where(df.tier == "P1", config.HAZARD_WEIGHT, 1)
    # Trailing 3 months smooths agencies that close in batches (EDC had zero closures inside March 2025).
    cap_start = date(start.year - (start.month <= 2), (start.month - 3) % 12 + 1, 1)
    cap_hours = (end - cap_start).days * 24
    closures = dict(con.execute("""
        SELECT agency, count(*) FROM silver_requests
        WHERE closed_local >= $s AND closed_local < $e AND duration_quality NOT IN ('negative', 'sentinel')
        GROUP BY agency""", {"s": cap_start, "e": end}).fetchall())
    return df, {a: n / cap_hours for a, n in closures.items()}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="cityops.sim")
    p.add_argument("--month", default="2025-03", help="YYYY-MM, inside the test window")
    p.add_argument("--capacity-factors", default="1.0,0.95")
    args = p.parse_args(argv)
    path = config.MODELS_DIR / f"{duration.MODEL_VERSION}.joblib"
    if not path.exists():
        raise SystemExit("no duration model; run `python -m cityops.duration` first")
    model = duration.load_model(path)
    with duckdb.connect(str(config.DB_PATH), read_only=True) as con:
        df, capacity = load_month(con, args.month, model)
        snap = snapshot(con)
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "snapshot": snap,
        "month": args.month, "tickets": len(df), "assumptions": ASSUMPTIONS,
        "tier_share": df.tier.value_counts(normalize=True).round(4).to_dict(),
        "p2_risk_threshold": config.P2_RISK, "hazard_types": sorted(config.HAZARD_TYPES),
        "runs": {},
    }
    for factor in (float(f) for f in args.capacity_factors.split(",")):
        cap = {a: c * factor for a, c in capacity.items()}
        report["runs"][f"capacity_x{factor:g}"] = {pol: score(df, simulate(df, cap, pol)) for pol in POLICIES}
    config.REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (config.REPORTS_DIR / "sim_eval.json").write_text(json.dumps(report, indent=2, default=str))
    print(json.dumps({k: report[k] for k in ("month", "tickets", "tier_share", "runs")}, indent=2))


if __name__ == "__main__":
    main()
