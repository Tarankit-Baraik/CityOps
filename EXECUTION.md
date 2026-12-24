# CityOps AI — full execution guide

All commands run from the repository root in Windows PowerShell.
The venv already exists; skip step 1 if `.venv\` is present.

---

## Step 0 — Prerequisites

| Item | Required? | Notes |
|---|---|---|
| Python 3.12+ | Yes | `python --version` to check |
| `.env` file | No, but recommended | Copy `.env.example` to `.env` |
| `SOCRATA_APP_TOKEN` in `.env` | Optional | Without it, 2022–2026 ingest takes ~1 hour |
| `GEMINI_API_KEY` in `.env` | Optional | Needed for Gemini router, Gemini briefing prose, Gemini report answers, Gemini-generated training text. Without it, keyword/template/extractive modes still work. **Gemini free tier: Google may use what you send.** |
| Internet connection | For ingest, map tiles, Gemini | Every other page works offline once data is built |
| ~2.1 GB free disk | Yes | 0.6 GB raw Parquet + 1.5 GB DuckDB |

---

## Step 1 — Set up the environment

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -c requirements-lock.txt -e ".[dev]"
```

Verify:

```powershell
.venv\Scripts\python -m pytest -q
```

All tests should pass (fixture-based, no network needed).

Also run the linter:

```powershell
.venv\Scripts\python -m ruff check .
```

---

## Step 2 — Activate the venv (every new terminal)

```powershell
.venv\Scripts\Activate.ps1
```

After activation, `python` and `pytest` resolve to the venv. All remaining steps assume activation
OR use the full `.venv\Scripts\python` prefix shown.

---

## Step 3 — Ingest 311 data (Socrata → raw Parquet)

### Full dataset (2022–2026, ~16.8 M rows, recommended)

```powershell
.venv\Scripts\python -m cityops.ingest backfill --start 2022-01 --end 2026-10
```

Writes `data/raw/month=YYYY-MM/*.parquet`, one folder per month. Skips already-downloaded months.
Without `SOCRATA_APP_TOKEN` this takes about an hour; with it, about 15 minutes.

### Small test slice (3 months, fast)

```powershell
.venv\Scripts\python -m cityops.ingest backfill --start 2026-08 --end 2026-10
```

Models trained on 3 months will not reproduce the documented scores, but the pipeline runs end-to-end.

### Incremental update (pull new data later)

```powershell
.venv\Scripts\python -m cityops.ingest update
```

---

## Step 4 — Build the silver layer

```powershell
.venv\Scripts\python -m cityops.silver
```

Reads all Parquet files. Writes `data/cityops.duckdb` (table `silver_requests`): de-duplicated,
NULL-cleaned, UTC durations, `duration_quality` flags, taxonomy category join.

---

## Step 5 — Build features

```powershell
.venv\Scripts\python -m cityops.features
```

Writes feature tables into `data/cityops.duckdb`. Features are point-in-time: backlog capped at
30 days, 7-day volume window, no future information.

---

## Step 6 — Fit baselines

```powershell
.venv\Scripts\python -m cityops.baselines
```

Writes `reports/baseline_eval.json`. These are the numbers the models must beat: routing accuracy
(segment-mode lookup) and duration P50 (segment-median).

---

## Step 7 — Train duration and SLA-risk models

```powershell
.venv\Scripts\python -m cityops.duration
```

Writes `data/models/duration-hgb-v1.joblib` and `reports/duration_eval.json`.
Trains on 2022–2023, validates on 2024, tests on 2025. Test scores: duration MAE 0.748 (baseline
0.784), SLA-risk AUC 0.706 (baseline 0.482).

---

## Step 8 — Build anomaly detection and duplicates

```powershell
.venv\Scripts\python -m cityops.anomaly
```

Writes `anomalies` table in DuckDB and `reports/anomaly_eval.json`. Weekly EWMA hotspot detection
tested with spike injection. Hotspot recall at k=8: 0.75 (baseline 0.69). Duplicate share: 32.6%.

---

## Step 9 — Run the queue simulator

```powershell
.venv\Scripts\python -m cityops.sim --month 2025-03
```

Writes `reports/sim_eval.json`. Replays one month as FIFO, tiered and earliest-deadline-first.
At 5% less capacity: tiered 31.8% breaches vs FIFO 38.6%.

---

## Step 10 — Train the text classifier

Build the class list, generate synthetic training text, then train:

```powershell
.venv\Scripts\python -m cityops.textclf classes
```

```powershell
.venv\Scripts\python -m cityops.textclf generate --source template
```

```powershell
.venv\Scripts\python -m cityops.textclf train --sources template
```

Writes `data/synthetic/`, `data/models/textclf-tfidf-lr-v1.joblib`, `reports/textclf_eval.json`.

**With `GEMINI_API_KEY`** (improves accuracy from 0.41 to 0.51 on hand-written complaints):

```powershell
.venv\Scripts\python -m cityops.textclf generate --source gemini --per-class 100
```

```powershell
.venv\Scripts\python -m cityops.textclf train --sources template,gemini
```

Gemini sends only public fields and synthetic prompts. The LLM cache in `data/llm_cache/` makes
reruns free.

---

## Step 11 — Index the Mayor's Management Report (RAG)

nyc.gov blocks automated downloads. Download this PDF manually in a browser:

> https://www.nyc.gov/assets/operations/downloads/pdf/mmr2026/2026_mmr.pdf

Save it to `data/rag/2026_mmr.pdf`, then:

```powershell
.venv\Scripts\python -m cityops.rag index
```

The first run downloads the embedding model (`BAAI/bge-small-en-v1.5`, ONNX, ~65 MB) from
Hugging Face into `data/models/embed`. All subsequent searches run offline.

Smoke test:

```powershell
.venv\Scripts\python -m cityops.rag ask "What share of potholes were repaired within 15 days?"
```

---

## Step 12 — Start the API and web frontend

**Stop any running ingest, silver or other pipeline steps first.** DuckDB allows one writer per file.

```powershell
.venv\Scripts\python -m uvicorn cityops.api:app --reload
```

| URL | What |
|---|---|
| http://127.0.0.1:8000/ | Web frontend (home map, triage, assistant, analytics, data quality, model evaluation) |
| http://127.0.0.1:8000/docs | FastAPI interactive API documentation |

The web frontend is plain HTML/CSS/JS with no build step; the API serves it from `web/`.
The home map needs internet for base tiles (OpenFreeMap + MapLibre via unpkg). Every other page
works offline.

---

## Step 13 — Explore the web frontend

### Home (`#/`)

A 1 km grid over NYC coloured by request volume. Use the map card (top right) to pick a period and
category. Hover a cell to see its count. Click a borough in the left panel to fly there.

### Triage queue (`#/triage`)

Import a day of tickets. Click a ticket to see its AI-suggested agency, priority tier (P1/P2/P3),
SLA-risk score and reasons. Approve, reject (reason required), assign, start, resolve or escalate.
Every action is recorded in an append-only audit log.

### Assistant (`#/assistant`)

Three tabs:

1. **Ask the data** — type a plain-English question; the router maps it to one allow-listed metric
   function and shows the function, arguments and raw rows. Mode: `keyword` (local) or `gemini`.
2. **Weekly briefing** — a template or Gemini prose summary of this week's key numbers.
3. **Policy documents** — search the Mayor's Management Report. Mode: `extractive` (quotes pages)
   or `gemini` (rephrases with `[n]` citations and a number check). Refuses when nothing matches.

### Analytics (`#/analytics`)

Pick Last 6 months / Month / Quarter / Year. Tiles show total requests, change vs prior period,
top category, busiest borough. Line chart: seven largest categories over time. Table: agency
resolution P50/P90. Backlog and hotspot tables below.

### Data quality (`#/quality`)

Stacked bar per agency showing share of `valid`, `open`, `date_only`, `midnight_bulk`, `zero`,
`negative`, `sentinel` flags. Blue = usable in models. Any other colour is excluded.

### Model evaluation (`#/models`)

Charts and numbers for every component: duration, SLA risk, hotspot detection, queue simulation,
text classifier, assistant router, RAG retrieval. Blue = model, grey = baseline. Toggle Charts /
Numbers. Click a report name to see the raw JSON.

---

## Step 14 — Run the extra evaluations

Scores the held-out sets and retraining variants without changing any model or config:

```powershell
.venv\Scripts\python evals/run_extra.py rag-split
```

```powershell
.venv\Scripts\python evals/run_extra.py assistant --mode keyword
```

```powershell
.venv\Scripts\python evals/run_extra.py assistant --mode gemini
```

```powershell
.venv\Scripts\python evals/run_extra.py textclf
```

```powershell
.venv\Scripts\python evals/run_extra.py ablation
```

New `reports/*.json` files are served by the API immediately (no restart needed); refresh the
browser Models page to see updated numbers.

---

## Step 15 — Static demo page (no backend)

```powershell
.venv\Scripts\python -m cityops.export_demo
```

```powershell
.venv\Scripts\python -m http.server 8600 --bind 127.0.0.1 --directory demo
```

Open http://127.0.0.1:8600. Contains aggregates only; no raw requests or personal data.

---

## Step 16 — Run with Docker (optional)

Requires Docker Desktop.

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

Web frontend at http://127.0.0.1:8000/, API docs at http://127.0.0.1:8000/docs.
Stop `docker compose up` before re-running any pipeline step (DuckDB one-writer limit).

---

## Quick reference — what each module writes

| Command | Key output |
|---|---|
| `ingest backfill` | `data/raw/month=YYYY-MM/*.parquet` |
| `silver` | `data/cityops.duckdb` → `silver_requests` |
| `features` | DuckDB feature tables |
| `baselines` | `reports/baseline_eval.json` |
| `duration` | `data/models/duration-hgb-v1.joblib`, `reports/duration_eval.json` |
| `anomaly` | DuckDB `anomalies` table, `reports/anomaly_eval.json` |
| `sim` | `reports/sim_eval.json` |
| `textclf classes/generate/train` | `data/synthetic/`, `data/models/textclf-*.joblib`, `reports/textclf_eval.json` |
| `rag index` | `data/rag/index.joblib`, `data/models/embed/` |
| `export_demo` | `demo/data.json` |

---

## Gotchas

- **DuckDB one-writer rule.** Stop the API and UI before running any pipeline step. Two writers
  produce a lock error.
- **uvicorn has no `.exe` in the venv.** Always run as `python -m uvicorn`, not `uvicorn`.
- **`pyarrow` version is pinned.** Do not let anything upgrade it past `26.0.1`; the DuckDB version
  requires this exact pin.
- **Date-only agencies.** DOB (88.9% midnight closures) and similar agencies have `duration_quality='date_only'`.
  Their durations are day-level only and are excluded from the duration model.
- **Gemini prompt cache.** The disk cache in `data/llm_cache/` is keyed by the full prompt text.
  After the `vocab()` sort fix, Gemini prompts are identical across runs, so reruns hit the cache
  and give the same score.
- **Textclf model hot-reload.** The API caches the classifier keyed on the model file's size and
  modification time. Retraining the model is picked up automatically; no API restart needed.
- **RAG embedding model.** Downloaded once into `data/models/embed/` on first `rag index` run.
  Subsequent runs are offline. Docker reuses it through the `data/` volume mount.
- **nyc.gov blocks automated downloads.** The MMR PDF must be downloaded by hand in a browser.

---

## Documented scores (test year 2025)

| Component | Model | Baseline |
|---|---|---|
| Duration P50, MAE on log1p(hours) | **0.748** | 0.784 (segment median) |
| SLA risk, AUC / Brier | **0.706 / 0.1072** | 0.482 / 0.1092 (segment rate) |
| Hotspots, recall at 1% false alarms | **0.75** | 0.69 (trailing z-score) |
| Queue simulation, breaches at −5% capacity | **31.8%** tiered | 38.6% FIFO, 36.8% deadline-first |
| Text classifier, 186 hand-written complaints: macro-F1 / accuracy / top-3 / agency | **0.41 / 0.51 / 0.76 / 0.61** | 0.36 / 0.41 / 0.66 / 0.55 (template only) |
| Assistant router, all 82 questions: tool + args | 0.92 keyword / 0.82 Gemini | — |
| RAG held-out 170 questions: hit@1 / hit@3 / hit@5 | **0.73 / 0.90 / 0.91** | — |
| RAG held-out, Gemini fact recall | **0.72** | 0.57 extractive |
