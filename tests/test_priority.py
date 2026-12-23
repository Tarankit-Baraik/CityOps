from datetime import datetime

import duckdb

from cityops import priority


def test_tiers_and_reasons():
    p1 = priority.tier("Sewer", 0.05, False)
    assert p1["tier"] == "P1" and p1["reasons"][0].startswith("hazard")
    assert {priority.tier(t, None, False)["tier"] for t in ("Elevator", "ELEVATOR", "ELECTRIC", "Electric")} == {"P1"}
    assert priority.tier(None, None, False)["tier"] == "P3"
    assert priority.tier("Illegal Parking", 0.4, False)["tier"] == "P2"
    assert priority.tier("Illegal Parking", None, True)["tier"] == "P2"
    p3 = priority.tier("Illegal Parking", 0.1, False)
    assert p3["tier"] == "P3" and p3["reasons"] == ["no hazard, risk or hotspot signal"]
    assert len(priority.tier("Sewer", 0.9, True)["reasons"]) == 3  # P1 keeps every reason


def test_recent_hotspot_uses_only_complete_prior_weeks(silver_db):
    with duckdb.connect(str(silver_db[0])) as con:
        assert not priority.recent_hotspot(con, "01 BRONX", "noise", datetime(2025, 1, 15))  # no table yet
        con.execute("CREATE TABLE anomalies AS SELECT TIMESTAMP '2025-01-06' AS week, '01 BRONX' AS community_board, "
                    "'noise' AS category")
        assert priority.recent_hotspot(con, "01 BRONX", "noise", datetime(2025, 1, 15))  # week before
        assert not priority.recent_hotspot(con, "01 BRONX", "noise", datetime(2025, 1, 8))  # same week: not complete
        assert not priority.recent_hotspot(con, "01 BRONX", "noise", datetime(2025, 2, 1))  # too old
        assert priority.category_of(con, "NYPD", "illegal parking") == "parking"
        assert priority.category_of(con, "DOT", "Illegal Parking") == "other"
