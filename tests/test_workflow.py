import sqlite3

import pytest
from fastapi.testclient import TestClient

from cityops.api import app
from cityops.workflow import TransitionError, Workflow

REQ = {"unique_key": "u1", "complaint_type": "Noise", "borough": "BRONX", "created_local": "2025-01-01 10:00:00"}


def suggestion(agency="NYPD", share=0.9):
    recs = [{"agency": agency, "n": 9, "share": share}] if agency else []
    return {"recommendations": recs, "needs_human_triage": share < 0.8, "model_version": "routing-majority-v1"}


@pytest.fixture
def wf(tmp_path):
    w = Workflow(tmp_path / "ops.sqlite")
    yield w
    w.close()


def test_happy_path_and_audit(wf):
    t = wf.create(REQ, suggestion(), {"sla_breach_probability": 0.3, "simulated_sla_hours": 10.0})
    assert t["state"] == "Suggested" and t["suggested_agency"] == "NYPD"
    for state in ("Approved", "Assigned", "In Progress", "Resolved"):
        t = wf.transition(t["id"], state, actor="dispatcher1")
    assert t["assigned_agency"] == "NYPD"
    assert [h["to_state"] for h in t["history"]] == ["New", "Suggested", "Approved", "Assigned", "In Progress",
                                                     "Resolved"]
    assert t["history"][2]["actor"] == "dispatcher1" and t["history"][1]["model_version"] == "routing-majority-v1"


def test_rules(wf):
    t = wf.create(REQ, suggestion(), None)
    with pytest.raises(TransitionError):
        wf.transition(t["id"], "Assigned", "d")  # must approve or reject first
    with pytest.raises(TransitionError):
        wf.transition(t["id"], "Rejected", "d")  # reason required
    wf.transition(t["id"], "Rejected", "d", reason="leak is inside the building")
    with pytest.raises(TransitionError):
        wf.transition(t["id"], "Assigned", "d")  # rejected -> agency required
    assert wf.transition(t["id"], "Assigned", "d", agency="HPD")["assigned_agency"] == "HPD"


def test_stale_transition_is_rejected(wf, tmp_path, monkeypatch):
    t = wf.create(REQ, suggestion(), None)
    other = Workflow(tmp_path / "ops.sqlite")  # a second dispatcher (or a double-click) on the same ticket
    seen = other.get(t["id"])
    wf.transition(t["id"], "Approved", "d1")
    monkeypatch.setattr(other, "get", lambda _id: seen)  # the second request decided on what it read before
    with pytest.raises(TransitionError, match="changed"):
        other.transition(t["id"], "Rejected", "d2", reason="duplicate")
    other.close()
    assert [h["to_state"] for h in wf.get(t["id"])["history"]] == ["New", "Suggested", "Approved"]


def test_no_suggestion_cannot_be_approved(wf):
    t = wf.create(REQ, suggestion(agency=None, share=0.0), None)
    with pytest.raises(TransitionError):
        wf.transition(t["id"], "Approved", "d")


def test_audit_is_append_only_and_duplicates_rejected(wf):
    wf.create(REQ, suggestion(), None)
    with pytest.raises(sqlite3.DatabaseError):
        wf.con.execute("UPDATE audit SET actor = 'x'")
    with pytest.raises(sqlite3.DatabaseError):
        wf.con.execute("DELETE FROM audit")
    with pytest.raises(sqlite3.IntegrityError):
        wf.create(REQ, suggestion(), None)


def test_ticket_api_flow(silver_db):
    c = TestClient(app)
    r = c.post("/api/v1/tickets/import", json={"day": "2023-02-01", "limit": 25}).json()
    assert r["created"] == 10
    assert c.post("/api/v1/tickets/import", json={"day": "2023-02-01"}).json()["created"] == 0
    tid = r["ticket_ids"][0]
    t = c.get(f"/api/v1/tickets/{tid}").json()
    assert t["suggested_agency"] == "NYPD" and t["sla_breach_probability"] is None  # no model trained
    assert c.post(f"/api/v1/tickets/{tid}/transition", json={"to_state": "Resolved", "actor": "d"}).status_code == 409
    assert c.post(f"/api/v1/tickets/{tid}/transition", json={"to_state": "Bogus", "actor": "d"}).status_code == 422
    ok = c.post(f"/api/v1/tickets/{tid}/transition", json={"to_state": "Approved", "actor": "d"})
    assert ok.status_code == 200 and ok.json()["state"] == "Approved"
    assert len(c.get("/api/v1/tickets", params={"state": "Approved"}).json()) == 1
    assert c.get("/api/v1/tickets/999").status_code == 404
    est = c.get("/api/v1/requests/t0/estimate").json()
    assert est["request"]["unique_key"] == "t0" and "agency" not in est["request"]
    assert t["priority"] == "P3"  # parking, no model risk, no anomalies table


def test_repeat_import_moves_on_to_the_next_requests(silver_db):
    c = TestClient(app)
    sizes = [c.post("/api/v1/tickets/import", json={"day": "2023-02-01", "limit": 4}).json()["created"]
             for _ in range(4)]
    assert sizes == [4, 4, 2, 0]  # 10 requests that day, none imported twice


def test_priority_stored_and_orders_queue(wf):
    low = wf.create(REQ, suggestion(), {"sla_breach_probability": 0.9, "simulated_sla_hours": 1.0},
                    {"tier": "P3", "reasons": ["x"]})
    high = wf.create(REQ | {"unique_key": "u2"}, suggestion(), {"sla_breach_probability": 0.1,
                                                                "simulated_sla_hours": 1.0},
                     {"tier": "P1", "reasons": ["hazard: y"]})
    assert [t["id"] for t in wf.list()] == [high["id"], low["id"]]
    assert high["priority"] == "P1" and "hazard" in high["priority_reasons"]


def test_concurrent_opens_do_not_lock(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / "ops.sqlite"
    Workflow(path).create(REQ, suggestion(), None)

    def open_and_list(_):
        w = Workflow(path)
        try:
            return len(w.list())
        finally:
            w.close()

    assert set(ThreadPoolExecutor(16).map(open_and_list, range(300))) == {1}  # was "database is locked"


def test_existing_database_switches_to_wal(tmp_path):
    path = tmp_path / "old.sqlite"
    Workflow(path).close()
    con = sqlite3.connect(path)
    con.execute("PRAGMA journal_mode = DELETE")  # a v2 file made before WAL was enabled on every open
    con.close()
    w = Workflow(path)
    assert w.con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    w.close()


def test_migrates_v1_database(tmp_path):
    path = tmp_path / "old.sqlite"
    con = sqlite3.connect(path)
    con.executescript("CREATE TABLE tickets (id INTEGER PRIMARY KEY, unique_key TEXT NOT NULL UNIQUE, "
                      "complaint_type TEXT, borough TEXT, created_local TEXT, state TEXT NOT NULL, "
                      "suggested_agency TEXT, confidence REAL, needs_human_triage INTEGER, "
                      "sla_breach_probability REAL, simulated_sla_hours REAL, assigned_agency TEXT, "
                      "model_version TEXT, updated_at TEXT NOT NULL); PRAGMA user_version = 1;")
    con.close()
    w = Workflow(path)
    assert w.con.execute("PRAGMA user_version").fetchone()[0] == 2
    assert w.create(REQ, suggestion(), None, {"tier": "P2", "reasons": ["r"]})["priority"] == "P2"
    w.close()
