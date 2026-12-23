"""FastAPI service over the metric layer. Read-only DuckDB; aggregated outputs only.

Run: uvicorn cityops.api:app --reload   (docs at /docs)
"""

import sqlite3
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

import duckdb
from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi import Path as PathParam
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from cityops import assistant, config, duration, llm, metrics, priority, rag, summary, textclf
from cityops.workflow import TransitionError, Workflow

app = FastAPI(
    title="CityOps AI",
    version="0.1.0",
    description="Decision support on NYC 311 open data. Not affiliated with NYC. "
    "311 is non-emergency: call 911 for emergencies.",
)


@app.middleware("http")
async def revalidate_web_files(request, call_next):
    """Browsers re-check web/ files on every load (a cheap 304 when unchanged), so an update never mixes
    a new stylesheet with an old script."""
    response = await call_next(request)
    if not request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response

Name = Annotated[str, Field(min_length=1, max_length=100)]


def db() -> Iterator[duckdb.DuckDBPyConnection]:
    if not config.DB_PATH.exists():
        raise HTTPException(503, "silver database not built; run `python -m cityops.silver`")
    con = duckdb.connect(str(config.DB_PATH), read_only=True)
    try:
        yield con
    finally:
        con.close()


DB = Annotated[duckdb.DuckDBPyConnection, Depends(db)]


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ValueError as e:  # allow-list violations from the metric layer
        raise HTTPException(422, str(e)) from None


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "database": config.DB_PATH.exists()}


@app.get("/api/v1/data/snapshot")
def data_snapshot(con: DB) -> dict:
    return metrics.snapshot(con)


@app.get("/api/v1/data/quality")
def data_quality(con: DB) -> list[dict]:
    return metrics.quality_report(con)


@app.get("/api/v1/analytics/volume")
def analytics_volume(
    con: DB,
    group_by: Annotated[list[str], Query()] = ["category"],  # noqa: B006 (FastAPI reads, never mutates)
    start: date | None = None,
    end: date | None = None,
    agency: str | None = None,
    borough: str | None = None,
    category: str | None = None,
    complaint_type: str | None = None,
    limit: Annotated[int, Query(ge=1, le=metrics.MAX_ROWS)] = 100,
) -> list[dict]:
    return _call(metrics.volume, con, group_by, start, end, limit, agency=agency, borough=borough,
                 category=category, complaint_type=complaint_type)


@app.get("/api/v1/analytics/unresolved")
def analytics_unresolved(con: DB, area: str = "community_board", category: str | None = None,
                         limit: Annotated[int, Query(ge=1, le=metrics.MAX_ROWS)] = 50) -> list[dict]:
    return _call(metrics.unresolved_by_area, con, area=area, category=category, limit=limit)


@app.get("/api/v1/analytics/grid")
def analytics_grid(con: DB, start: date | None = None, end: date | None = None,
                   category: str | None = None) -> dict:
    """Request counts on a ~1 km square grid (cells under metrics.GRID_MIN_N requests are dropped)."""
    return {"dlat": metrics.GRID_DLAT, "dlon": metrics.GRID_DLON, "min_n": metrics.GRID_MIN_N,
            "cells": metrics.grid(con, start, end, category)}


@app.get("/api/v1/analytics/agencies")
def analytics_agencies(con: DB, start: date | None = None, end: date | None = None) -> list[dict]:
    return metrics.agency_resolution_stats(con, start, end)


@app.get("/api/v1/analytics/benchmark")
def analytics_benchmark(con: DB, complaint_type: str, agency: str | None = None,
                        borough: str | None = None) -> dict:
    return metrics.benchmark(con, complaint_type, agency, borough)


class TriageRequest(BaseModel):
    complaint_type: Name
    descriptor: Name | None = None  # the detail separates names that agencies share


class DurationRequest(BaseModel):
    complaint_type: Name
    agency: Name | None = None
    borough: Name | None = None


@app.post("/api/v1/requests/triage")
def triage(req: TriageRequest, con: DB) -> dict:
    result = metrics.route(con, req.complaint_type, descriptor=req.descriptor)
    if not result["recommendations"]:
        result["needs_human_triage"] = True
        result["reason"] = "no history for this problem type in the trailing window"
    return result | {"snapshot_id": metrics.snapshot(con)["snapshot_id"]}


@app.post("/api/v1/requests/duration-estimate")
def duration_estimate(req: DurationRequest, con: DB) -> dict:
    bench = metrics.benchmark(con, req.complaint_type, req.agency, req.borough)
    simulated_sla = {"label": "Simulated SLA (assumption)", "rule": "segment P90",
                     "hours": bench.get("p90_hours")}
    return {"historical_benchmark": bench, "simulated_sla": simulated_sla,
            "published_target": None,  # only where an official, comparable target is sourced
            "snapshot_id": metrics.snapshot(con)["snapshot_id"]}


@app.get("/api/v1/evaluation/summary")
def evaluation_summary() -> dict:
    reports = config.read_reports()
    if not reports:
        raise HTTPException(404, "no evaluation yet; run `python -m cityops.baselines`")
    return reports


def _model() -> dict | None:
    path = config.MODELS_DIR / f"{duration.MODEL_VERSION}.joblib"
    return duration.load_model(path) if path.exists() else None


@app.get("/api/v1/requests/{unique_key}/estimate")
def request_estimate(unique_key: Annotated[str, PathParam(max_length=20)], con: DB) -> dict:
    req = metrics.intake(con, unique_key=unique_key)
    if not req:
        raise HTTPException(404, "unknown request")
    model = _model()
    return {"request": req[0],
            "model_estimate": duration.score(con, model, [unique_key]).get(unique_key) if model else None,
            "model_note": None if model else "no trained model; run `python -m cityops.duration`"}


# ---- Ticket workflow (SQLite). Demo has no auth: `actor` is self-declared. ----

def ops() -> Iterator[Workflow]:
    config.OPS_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    wf = Workflow(config.OPS_DB_PATH)
    try:
        yield wf
    finally:
        wf.close()


OPS = Annotated[Workflow, Depends(ops)]
State = Literal["New", "Suggested", "Approved", "Rejected", "Assigned", "In Progress", "Resolved", "Escalated"]


class ImportRequest(BaseModel):
    day: date
    limit: Annotated[int, Field(ge=1, le=200)] = 25


class TransitionRequest(BaseModel):
    to_state: State
    actor: Annotated[str, Field(min_length=1, max_length=50)]
    reason: Annotated[str, Field(max_length=500)] | None = None
    agency: Annotated[str, Field(max_length=20)] | None = None


def _create(con, wf: Workflow, req: dict, risk: dict | None) -> dict:
    created = req["created_local"]
    # history before intake only
    suggestion = metrics.route(con, req["complaint_type"], as_of=created, descriptor=req["descriptor"])
    recs = suggestion["recommendations"]
    category = priority.category_of(con, recs[0]["agency"] if recs else None, req["complaint_type"])
    hotspot = priority.recent_hotspot(con, req["community_board"], category, created)
    tier = priority.tier(req["complaint_type"], risk and risk["sla_breach_probability"], hotspot)
    return wf.create(req, suggestion, risk, tier)


@app.post("/api/v1/tickets/import")
def tickets_import(body: ImportRequest, con: DB, wf: OPS) -> dict:
    """Replay historical requests created on `day` as new tickets (skips ones already imported)."""
    created = []
    reqs = metrics.intake(con, day=body.day, limit=body.limit, skip=wf.keys())
    model = _model()
    risks = duration.score(con, model, [r["unique_key"] for r in reqs]) if model and reqs else {}
    for req in reqs:
        try:
            created.append(_create(con, wf, req, risks.get(req["unique_key"]))["id"])
        except sqlite3.IntegrityError:
            continue
    return {"created": len(created), "ticket_ids": created}


@app.get("/api/v1/tickets")
def tickets_list(wf: OPS, state: State | None = None,
                 limit: Annotated[int, Query(ge=1, le=500)] = 100) -> list[dict]:
    return wf.list(state, limit)


@app.get("/api/v1/tickets/{ticket_id}")
def tickets_get(ticket_id: int, wf: OPS) -> dict:
    try:
        return wf.get(ticket_id)
    except KeyError:
        raise HTTPException(404, "unknown ticket") from None


@app.post("/api/v1/tickets/{ticket_id}/transition")
def tickets_transition(ticket_id: int, body: TransitionRequest, wf: OPS) -> dict:
    try:
        return wf.transition(ticket_id, body.to_state, body.actor, body.reason, body.agency)
    except KeyError:
        raise HTTPException(404, "unknown ticket") from None
    except TransitionError as e:
        raise HTTPException(409, str(e)) from None


class ClassifyRequest(BaseModel):
    text: Annotated[str, Field(min_length=3, max_length=1000)]


@app.post("/api/v1/requests/classify")
def classify(body: ClassifyRequest) -> dict:
    """Free-text complaint -> top problem types + agency. Text goes only to TF-IDF (no LLM) and is not logged."""
    path = config.MODELS_DIR / f"{textclf.MODEL_VERSION}.joblib"
    if not path.exists():
        raise HTTPException(503, "no text classifier; run `python -m cityops.textclf train`")
    model = duration.load_model(path)
    return textclf.predict(model, [body.text])[0] | {
        "model_version": model["version"], "trained_on": model["sources"],
        "confidence_threshold": textclf.TEXT_CONFIDENCE,
        "note": "Trained on synthetic complaint text; trusted accuracy comes from the hand-written test set."}


@app.get("/api/v1/analytics/hotspots")
def analytics_hotspots(con: DB, limit: Annotated[int, Query(ge=1, le=metrics.MAX_ROWS)] = 50) -> list[dict]:
    """Community board x category weeks far above their EWMA expectation (complaint counts, de-duplicated)."""
    try:
        return metrics.hotspots(con, limit)
    except LookupError as e:
        raise HTTPException(404, str(e)) from None


_VOCAB: dict[str, tuple[list[str], list[str]]] = {}  # snapshot_id -> (complaint types, categories)


class AssistantRequest(BaseModel):
    question: Annotated[str, Field(min_length=3, max_length=500)]
    mode: Literal["keyword", "gemini"] = "keyword"


@app.post("/api/v1/assistant/query")
def assistant_query(body: AssistantRequest, con: DB) -> dict:
    """Question -> one allow-listed metric function. gemini mode sends the question to Gemini free tier."""
    snap = metrics.snapshot(con)["snapshot_id"]
    if snap not in _VOCAB:
        _VOCAB[snap] = assistant.vocab(con)
    types, cats = _VOCAB[snap]
    try:
        return assistant.answer(body.question, body.mode, types, cats, con)
    except llm.LLMError as e:
        raise HTTPException(503, str(e)) from None


@app.get("/api/v1/summary")
def status_summary(con: DB, mode: Literal["template", "gemini"] = "template") -> dict:
    """Weekly operations briefing. Numbers come from SQL; Gemini prose is rejected if it adds any number."""
    try:
        return summary.summarize(con, mode)
    except llm.LLMError as e:
        raise HTTPException(503, str(e)) from None


class PolicyQuestion(BaseModel):
    question: Annotated[str, Field(min_length=3, max_length=500)]
    mode: Literal["extractive", "gemini"] = "extractive"


@app.post("/api/v1/rag/query")
def rag_query(body: PolicyQuestion) -> dict:
    """Question over indexed official reports (MMR): cited excerpts, or a refusal when nothing matches."""
    try:
        return rag.answer(rag.load_index(rag.INDEX), body.question, body.mode)
    except (llm.LLMError, rag.RAGError) as e:
        raise HTTPException(503, str(e)) from None


# Web frontend (web/): mounted last so every API route above wins.
WEB_DIR = Path("web")
if WEB_DIR.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")
