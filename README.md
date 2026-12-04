# CityOps AI

Offline decision-support system for NYC 311 service requests: routing suggestions, resolution-time and
SLA-risk estimates, priority tiers, a human-approved triage workflow with an audit log, and workload/hotspot
analytics — built on 16.8M public NYC Open Data records (`erm2-nwe9`, 2022-01 → 2026-10).

Not affiliated with the City of New York. 311 is non-emergency: call 911 for emergencies.

## Data semantics that shape the design

- **No citizen-written text exists.** "Additional Details" (`descriptor_2`) holds coded values, so a text
  classifier needs synthetic training text and a hand-written test set.
- **Routing is almost a lookup.** The problem type alone gives 99.5% agency accuracy; the real cases are the shared
  problems (Encampment: NYPD vs DHS).
- **Closed is not resolved,** and timestamps are messy: DOB records 87.7% of closures as dates without times
  (`date_only`), DOT has 8% zero-length and 1.3% negative durations, DSNY 5.9% bulk midnight closures. Every row
  carries a `duration_quality` flag; models train on `valid` rows only.
- **A complaint count is not a problem count.** 32.5% of requests repeat a nearby same-type request within 3 days
  (heat/hot water 57%, noise 48%).
- **Open tickets are right-censored.** A ticket still open past its SLA is a known breach; one that is younger is
  unlabelled, not "on time".

Three kinds of duration are labelled separately everywhere:

| Label | Meaning |
|---|---|
| Published target | An official agency target, shown only where a comparable one is sourced (none yet) |
| Historical benchmark | P50/P75/P90 of valid closed durations for the segment, trailing 12 months |
| Simulated SLA (assumption) | Segment P90 from the training window, used for risk and simulation |

## Results vs baselines (test year 2025)

| Component | Model | Baseline |
|---|---|---|
| Duration P50, MAE on log1p(hours) | **0.750** | 0.784 (segment median) |
| SLA risk, AUC / Brier | **0.706 / 0.1072** | 0.487 / 0.1092 (segment rate) |
| Hotspots, recall at 1% false alarms (spike 8×√mean) | **0.75** | 0.69 (trailing z-score) |
| Queue simulation, breaches with 5% less capacity | **31.3%** tiered | 38.6% FIFO, 36.8% deadline-first |
| Text classifier, 186 hand-written complaints: macro-F1 / accuracy / top-3 / agency | **0.41 / 0.51 / 0.76 / 0.61** (template + Gemini text) | 0.36 / 0.41 / 0.66 / 0.55 (template text only) |
| Text classifier, 117 LLM-written complaints (untrusted: same style as training text) | 0.82 / 0.80 / 0.93 / 0.89 | — |
| Assistant router, tool + arguments correct (50 golden questions) | 0.85 Gemini (re-run 4 Dec 2026, stable prompt) | 1.00 keyword rules (in-sample: written with the questions) |
| Assistant router, 32 questions added 4 Dec 2026 (held-out for the rules) | 0.77 Gemini (drops borough and date arguments) | **0.81** keyword rules; refused 5/6 out-of-scope |
| Report search (RAG), right page in top 1 / 3 / 5 (44 owner questions, tuned on) | **0.55 / 0.70 / 0.75** hybrid, off-topic refused 10/10 | 0.41 / 0.59 / 0.66 TF-IDF only, refused 5/10 |
| Report search, held-out 170 questions: top 1 / 3 / 5; report figures shown (extractive / Gemini) | **0.73 / 0.90 / 0.91**; facts 0.57 / **0.72**; Gemini refuses 11/17 unanswerable | — (never tuned on) |

The duration gain is small. At nominal capacity a simple deadline rule beats the tiered queue (17.7% vs 18.8%).
Details, per-borough errors and caveats: [docs/model_cards.md](docs/model_cards.md) and
[first_master_cityops_plan.md §13.1](first_master_cityops_plan.md).

## Run with Docker

Requires Docker Desktop. Copy `.env.example` to `.env` (optional keys), then:

```powershell
docker compose build
```

```powershell
docker compose run --rm api python -m cityops.ingest backfill --start 2025-01 --end 2025-03
```

```powershell
docker compose run --rm api sh -c "python -m cityops.silver && python -m cityops.features && python -m cityops.anomaly"
```

```powershell
docker compose up
```

Web frontend: http://127.0.0.1:8000/ · API docs: http://127.0.0.1:8000/docs · Streamlit UI: http://localhost:8501. Stop `docker compose up` before re-running the
pipeline: DuckDB allows one writer per file. The full 2022+ evaluation needs `--start 2022-01 --end 2026-10`
and then the commands in the next section.

## Run locally (Windows PowerShell)

```powershell
python -m venv .venv
.venv\Scripts\pip install -c constraints.txt -e ".[dev,ui]"
.venv\Scripts\python -m cityops.ingest backfill --start 2022-01 --end 2026-10
.venv\Scripts\python -m cityops.silver
.venv\Scripts\python -m cityops.features
.venv\Scripts\python -m cityops.baselines
.venv\Scripts\python -m cityops.duration
.venv\Scripts\python -m cityops.anomaly
.venv\Scripts\python -m cityops.sim --month 2025-03
.venv\Scripts\python -m cityops.textclf classes
.venv\Scripts\python -m cityops.textclf generate --source template
.venv\Scripts\python -m cityops.textclf train --sources template
.venv\Scripts\python -m uvicorn cityops.api:app
```

Open http://127.0.0.1:8000/ for the web frontend (home map, triage queue, assistant, analytics, data quality, model
evaluation). The map's base tiles come from OpenFreeMap, so the map needs internet; every other page works offline.
The older Streamlit UI still runs in a second terminal:

```powershell
.venv\Scripts\streamlit run ui/app.py
```

Step-by-step guide to running, adding evaluation questions and complaints, retraining and reading the scores:
[docs/GUIDE.md](docs/GUIDE.md).

With a Gemini key in `.env`, add LLM-generated training text and retrain:

```powershell
.venv\Scripts\python -m cityops.textclf generate --source gemini --per-class 100
.venv\Scripts\python -m cityops.textclf train --sources template,gemini
```

- `SOCRATA_APP_TOKEN` raises Socrata rate limits; without it the 2022+ pull takes about an hour (run month ranges
  in parallel).
- Disk: ~0.6 GB raw Parquet + ~1.5 GB DuckDB.
- Gemini free tier: Google may use what you send, so only public fields and synthetic prompts go to it.

## Policy documents (RAG)

nyc.gov blocks automated downloads, so download the Fiscal 2026 Mayor's Management Report in a browser
(https://www.nyc.gov/assets/operations/downloads/pdf/mmr2026/2026_mmr.pdf) into `data/rag/`, then:

```powershell
.venv\Scripts\python -m cityops.rag index
```

The first index downloads the embedding model (`BAAI/bge-small-en-v1.5`, ONNX, ~65 MB) from Hugging Face into
`data/models/embed`; after that, search runs offline (Docker reuses it through the `data/` mount).

```powershell
.venv\Scripts\python -m cityops.rag ask "What share of potholes were repaired within 15 days?"
```

Evaluate retrieval on `evals/rag_questions.jsonl`; `rag pages "phrase" ...` finds the page numbers for new questions:

```powershell
.venv\Scripts\python -m cityops.rag eval
```

## Static demo

A frozen-snapshot demo page (no backend) lives in `demo/`. Rebuild its data and preview it locally:

```powershell
.venv\Scripts\python -m cityops.export_demo
```

```powershell
.venv\Scripts\python -m http.server 8600 --bind 127.0.0.1 --directory demo
```

Open http://127.0.0.1:8600. The project is offline only: the page is viewed locally and not published.

## Layout

| Path | Purpose |
|---|---|
| `src/cityops/ingest.py` | Socrata monthly backfill + `:updated_at` incremental, manifests, count reconciliation, schema-drift abort |
| `src/cityops/silver.py` | Dedupe, null normalization, UTC durations, `duration_quality` flags, taxonomy join |
| `src/cityops/taxonomy.csv` | (agency, problem) → canonical category |
| `src/cityops/metrics.py` | Metric layer: allow-listed, parameterized analytics; routing baseline; benchmarks |
| `src/cityops/baselines.py` | Routing and duration baselines on a chronological split |
| `src/cityops/features.py` | Point-in-time intake features (30-day backlog, 7-day volume) |
| `src/cityops/duration.py` | P50 duration + SLA-risk models, paired evaluation against the baseline |
| `src/cityops/priority.py` | P1/P2/P3 tiers with reasons (hazard list, SLA risk, recent hotspot) |
| `src/cityops/workflow.py` | Ticket state machine + append-only audit log (SQLite) |
| `src/cityops/anomaly.py` | Duplicates, weekly EWMA hotspots, spike-injection evaluation |
| `src/cityops/sim.py` | Replay simulator: FIFO vs tiered vs earliest-deadline-first |
| `src/cityops/assistant.py` | Assistant: question → one allow-listed metric function (keyword or Gemini router) |
| `src/cityops/summary.py` | Weekly briefing: SQL facts, template or Gemini prose with a number check |
| `src/cityops/export_demo.py` | Aggregate-only JSON for the static demo |
| `demo/` | Static demo page (`index.html` + `data.json`) |
| `src/cityops/rag.py` | Cited retrieval over the Mayor's Management Report PDF (local embeddings + TF-IDF, refusal floor) |
| `src/cityops/llm.py` | Gemini (AI Studio free tier) client: JSON output, retries, disk cache |
| `src/cityops/textclf.py` | Synthetic complaint text (templates / Gemini) and TF-IDF + LR classifier |
| `src/cityops/api.py` | FastAPI service |
| `web/` | Web frontend (no build step, served by the API at `/`): NYC grid map home, triage, assistant, analytics, data quality, model evaluation |
| `ui/app.py` | Streamlit operations UI (older) |
| `evals/run_extra.py` | Extra scoring: original vs added questions, LLM-written complaints, retraining variants |
| `evals/` | Test sets with their provenance; `handwritten_complaints.csv` is person-written and never sent to an LLM (see `evals/README.md`) |
| `reports/` | Evaluation outputs from the pinned snapshot |
| `docs/model_cards.md` | What each model does, its numbers and its limits |
| `tests/` | Fixture-based tests (no network) |

Design decisions, threat model, leakage policy and the full phase plan live in
[first_master_cityops_plan.md](first_master_cityops_plan.md).

## Tests

```powershell
.venv\Scripts\python -m pytest -q
```

## Limitations

No connection to NYC systems, no user accounts (audit-log names are entered by hand), simulated
SLAs, simulation results are not real-world outcomes, and the P1 hazard list is a proposal pending review.

Data: NYC Open Data, 311 Service Requests from 2020 to Present. Use is subject to NYC Open Data terms of use.
