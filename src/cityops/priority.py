"""Priority tiers: a transparent rule on top of model outputs, never a learned score.

P1: hazard problem type (config.HAZARD_TYPES). P2: SLA breach probability >= config.P2_RISK, or the
ticket's community board x category was flagged unusual in one of the two complete weeks before it.
P3: everything else. Every tier carries its reasons.
"""

from cityops import config

RANK = {"P1": 1, "P2": 2, "P3": 3}
# Agencies spell the same type differently and rename it: DOB "Elevator", HPD "ELEVATOR", then "Elevator" (Dec 2026).
HAZARDS = {k.upper(): v for k, v in config.HAZARD_TYPES.items()}


def tier(complaint_type: str | None, sla_breach_probability: float | None, hotspot: bool) -> dict:
    reasons = []
    hazard = HAZARDS.get((complaint_type or "").upper())
    if hazard:
        reasons.append(f"hazard: {hazard}")
    if sla_breach_probability is not None and sla_breach_probability >= config.P2_RISK:
        reasons.append(f"SLA breach probability {sla_breach_probability:.2f} >= {config.P2_RISK}")
    if hotspot:
        reasons.append("unusual volume in this community board and category in the last two weeks")
    level = "P1" if hazard else "P2" if reasons else "P3"
    return {"tier": level, "reasons": reasons or ["no hazard, risk or hotspot signal"]}


def recent_hotspot(con, community_board: str | None, category: str | None, created) -> bool:
    """Point-in-time: only weeks that were complete before `created` count."""
    if not community_board or not category or not con.execute(
            "SELECT count(*) FROM information_schema.tables WHERE table_name = 'anomalies'").fetchone()[0]:
        return False
    return con.execute("""
        SELECT count(*) > 0 FROM anomalies
        WHERE community_board = $b AND category = $c
          AND week >= date_trunc('week', CAST($t AS TIMESTAMP)) - INTERVAL 14 DAY
          AND week < date_trunc('week', CAST($t AS TIMESTAMP))""",
        {"b": community_board, "c": category, "t": created}).fetchone()[0]


def category_of(con, agency: str | None, complaint_type: str) -> str:
    row = con.execute("SELECT category FROM taxonomy WHERE agency = $a AND upper(complaint_type) = upper($t)",
                      {"a": agency, "t": complaint_type}).fetchone()
    return row[0] if row else "other"
