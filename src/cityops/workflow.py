"""Ticket workflow (SQLite): the model only suggests; a human approves, rejects and assigns.

New -> Suggested -> Approved | Rejected -> Assigned -> In Progress -> Resolved | Escalated
Every transition appends to `audit`; triggers make the audit log append-only.
"""

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

TRANSITIONS = {
    "New": {"Suggested"},
    "Suggested": {"Approved", "Rejected"},
    "Approved": {"Assigned"},
    "Rejected": {"Assigned"},
    "Assigned": {"In Progress"},
    "In Progress": {"Resolved", "Escalated"},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY,
    unique_key TEXT NOT NULL UNIQUE,
    complaint_type TEXT, borough TEXT, created_local TEXT,
    state TEXT NOT NULL,
    suggested_agency TEXT, confidence REAL, needs_human_triage INTEGER,
    sla_breach_probability REAL, simulated_sla_hours REAL,
    assigned_agency TEXT, model_version TEXT,
    updated_at TEXT NOT NULL,
    priority TEXT, priority_reasons TEXT
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY,
    ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    at TEXT NOT NULL, actor TEXT NOT NULL,
    from_state TEXT, to_state TEXT NOT NULL,
    model_version TEXT, confidence REAL, reason TEXT, detail TEXT
);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit
    BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit
    BEGIN SELECT RAISE(ABORT, 'audit log is append-only'); END;
PRAGMA user_version = 2;
"""
MIGRATIONS = {  # from user_version -> SQL that brings it to the next version
    1: "ALTER TABLE tickets ADD COLUMN priority TEXT; ALTER TABLE tickets ADD COLUMN priority_reasons TEXT;"
       "PRAGMA user_version = 2;",
}


class TransitionError(ValueError):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Workflow:
    def __init__(self, path: Path | str):
        self.con = sqlite3.connect(path, timeout=10)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        start = self.con.execute("PRAGMA user_version").fetchone()[0]
        while (version := self.con.execute("PRAGMA user_version").fetchone()[0]) in MIGRATIONS:
            self.con.executescript(MIGRATIONS[version])
        if start < 2:  # new or migrated file only: the schema script writes, and a write on every open locks readers
            self.con.executescript(SCHEMA)
        # Every open, so files created before WAL was added convert too; a no-op once the file is in WAL.
        self.con.execute("PRAGMA journal_mode = WAL")  # readers no longer wait for a writer

    def close(self) -> None:
        self.con.close()

    def _audit(self, ticket_id: int, actor: str, from_state: str | None, to_state: str, **extra) -> None:
        self.con.execute(
            "INSERT INTO audit (ticket_id, at, actor, from_state, to_state, model_version, confidence, reason, detail)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (ticket_id, _now(), actor, from_state, to_state, extra.get("model_version"), extra.get("confidence"),
             extra.get("reason"), json.dumps(extra["detail"]) if extra.get("detail") is not None else None))

    def create(self, request: dict, suggestion: dict, risk: dict | None, priority: dict | None = None) -> dict:
        """Create a ticket from a request and record the model suggestion (New -> Suggested)."""
        recs = suggestion["recommendations"]
        top = recs[0] if recs else {}
        priority = priority or {"tier": None, "reasons": []}
        with self.con:  # one transaction: ticket + both audit rows, or nothing
            cur = self.con.execute(
                "INSERT INTO tickets (unique_key, complaint_type, borough, created_local, state, updated_at)"
                " VALUES (?, ?, ?, ?, 'New', ?)",
                (request["unique_key"], request["complaint_type"], request["borough"],
                 str(request["created_local"]), _now()))
            tid = cur.lastrowid
            self._audit(tid, "system", None, "New")
            self.con.execute(
                "UPDATE tickets SET state = 'Suggested', suggested_agency = ?, confidence = ?, needs_human_triage = ?,"
                " sla_breach_probability = ?, simulated_sla_hours = ?, model_version = ?, updated_at = ?,"
                " priority = ?, priority_reasons = ? WHERE id = ?",
                (top.get("agency"), top.get("share"), int(suggestion["needs_human_triage"]),
                 risk and risk["sla_breach_probability"], risk and risk["simulated_sla_hours"],
                 suggestion["model_version"], _now(), priority["tier"], json.dumps(priority["reasons"]), tid))
            self._audit(tid, "system", "New", "Suggested", model_version=suggestion["model_version"],
                        confidence=top.get("share"),
                        detail={"recommendations": recs, "risk": risk, "priority": priority})
        return self.get(tid)

    def transition(self, ticket_id: int, to_state: str, actor: str, reason: str | None = None,
                   agency: str | None = None) -> dict:
        t = self.get(ticket_id)
        if to_state not in TRANSITIONS.get(t["state"], set()):
            raise TransitionError(f"cannot go from {t['state']} to {to_state}")
        if to_state in ("Rejected", "Escalated") and not reason:
            raise TransitionError(f"{to_state} requires a reason")
        if to_state == "Approved" and not t["suggested_agency"]:
            raise TransitionError("no suggestion to approve; reject with a reason and assign manually")
        assigned = t["assigned_agency"]
        if to_state == "Assigned":
            assigned = t["suggested_agency"] if t["state"] == "Approved" else agency
            if not assigned:
                raise TransitionError("a rejected suggestion needs an agency to assign")
        with self.con:
            # Only from the state checked above: a double-click or a second dispatcher must not move it twice.
            cur = self.con.execute("UPDATE tickets SET state = ?, assigned_agency = ?, updated_at = ? "
                                   "WHERE id = ? AND state = ?", (to_state, assigned, _now(), ticket_id, t["state"]))
            if cur.rowcount != 1:
                raise TransitionError(f"ticket changed from {t['state']} while this move was checked; reload it")
            self._audit(ticket_id, actor, t["state"], to_state, model_version=t["model_version"],
                        confidence=t["confidence"], reason=reason,
                        detail={"agency": assigned} if to_state == "Assigned" else None)
        return self.get(ticket_id)

    def get(self, ticket_id: int) -> dict:
        row = self.con.execute("SELECT * FROM tickets WHERE id = ?", (ticket_id,)).fetchone()
        if row is None:
            raise KeyError(ticket_id)
        history = [dict(r) for r in self.con.execute("SELECT * FROM audit WHERE ticket_id = ? ORDER BY id",
                                                     (ticket_id,))]
        return dict(row) | {"history": history}

    def keys(self) -> list[str]:
        """unique_key of every ticket (shortcut: all keys, fine for a local queue; filter by day if it grows large)."""
        return [r[0] for r in self.con.execute("SELECT unique_key FROM tickets")]

    def list(self, state: str | None = None, limit: int = 100) -> list[dict]:
        return [dict(r) for r in self.con.execute(
            "SELECT * FROM tickets WHERE (? IS NULL OR state = ?)"
            " ORDER BY priority IS NULL, priority, sla_breach_probability IS NULL, sla_breach_probability DESC, id"
            " LIMIT ?",
            (state, state, limit))]
