# CityOps AI — Repository Coverage Audit

Companion to `MASTER_PROJECT_DEEP_DIVE_AND_INTERVIEW_BIBLE.md`. This file records what exists in the repository, what was inspected, and what could not be fully inspected.

- **Audit date:** 7 December 2026
- **Commit inspected:** `9630fbe` (branch `main`, "Merge pull request #11: Data semantics reference; close remaining plan items")
- **Tracked files:** 81 (`git ls-files`)
- **Untracked files in the working tree:** `EXECUTION.md` (committed later), `.vscode/settings.json`
- **Ignored local artifacts present on disk:** `.env`, `HANDOFF.md`, `data/` (3.0 GB), `.venv/`, caches, `src/cityops.egg-info/`, `.claude/`
- **Verification run during the audit:** `pytest -q` → **97 passed, 1 warning in 15.82 s** (Python 3.12.3, project `.venv`); `ruff check src tests evals` → **All checks passed!**
- **Nothing in the project was modified during the audit.** Afterwards, four findings were fixed on request (commit `aa05856`): `src/cityops/workflow.py`, `src/cityops/metrics.py`, `src/cityops/api.py`, `web/app.js`, `web/index.html`, `tests/test_workflow.py` (+2 tests).
- **Re-checked on 24 December 2026:** line counts, test counts and scores in §2 match commit `5e7c95b`. The rest describes the audit day, so files added later are not listed.

---

## 1. Full directory tree (tracked files, plus relevant untracked and ignored items)

```text
CityOps/
├── .dockerignore                 # files kept out of the Docker build context
├── .env                          # [ignored, local] real secrets: never committed (checked with git log)
├── .env.example                  # template of the environment variables, dummy values
├── .github/
│   └── workflows/
│       └── ci.yml                # GitHub Actions: install pinned deps, ruff, pytest
├── .gitignore                    # keeps .venv, data/, .env, caches, HANDOFF.md out of git
├── .vscode/
│   └── settings.json             # [untracked] VS Code: load .env into terminals
├── Dockerfile                    # python:3.12-slim image, non-root user, uvicorn on :8000
├── EXECUTION.md                  # owner's step-by-step execution guide
├── HANDOFF.md                    # [ignored, local] owner/assistant handoff notes (4 Dec 2026)
├── README.md                     # project overview, results table, run instructions, layout
├── compose.yaml                  # Docker Compose: one `api` service bound to 127.0.0.1:8000
├── requirements-lock.txt         # exact versions of every installed package (pip freeze)
├── first_master_cityops_plan.md  # 869-line master plan: decisions, phases, measured results
├── pyproject.toml                # package metadata, pinned direct dependencies, pytest/ruff config
├── data/                         # [ignored, local] 3.0 GB of generated data and models
│   ├── cityops.duckdb            # 2.49 GB analytics database (silver, features, anomalies…)
│   ├── ops.sqlite                # 57 KB ticket workflow + audit log
│   ├── raw/                      # 58 month folders month=YYYY-MM/ (part.parquet + manifest.json)
│   ├── models/                   # duration-hgb-v1.joblib, textclf-tfidf-lr-v1.joblib, embed/
│   ├── rag/                      # 2026_mmr.pdf, index.joblib, archive/ (2024, 2025 MMR, not indexed)
│   ├── synthetic/                # classes.json, template.csv, gemini.csv
│   ├── llm_cache/                # 800 cached Gemini responses (JSON)
│   └── smoke_eval.json           # early smoke-run baseline (2 months, snapshot ccb3137c23a9)
├── demo/
│   ├── data.json                 # aggregate-only export for the static demo (115 KB)
│   └── index.html                # self-contained static demo page (no backend)
├── docs/
│   ├── GUIDE.md                  # run / evaluate / improve guide (579 lines)
│   ├── data_semantics.md         # what every figure means; field eligibility
│   ├── model_cards.md            # one card per model with numbers and limits
│   └── study/                    # [created by this audit] the four study documents
├── evals/
│   ├── README.md                 # provenance and rules for every evaluation set
│   ├── assistant_golden.jsonl    # 82 router questions with expected tool + args
│   ├── handwritten_complaints.csv# 186 person-written complaints (the only trusted text test set)
│   ├── llm_complaints.csv        # 117 LLM-written complaints (untrusted comparison set)
│   ├── rag_heldout.jsonl         # 170 held-out report questions (test only)
│   ├── rag_questions.jsonl       # 54 owner questions used to tune the RAG floor and weight
│   └── run_extra.py              # extra evaluations that reuse src/ functions
├── reports/                      # 15 evaluation JSON files produced by the pipeline
│   ├── anomaly_eval.json  assistant_eval_gemini.json  assistant_eval_keyword.json
│   ├── assistant_split_gemini.json  assistant_split_keyword.json  baseline_eval.json
│   ├── duration_by_agency.json  duration_eval.json  rag_eval.json  rag_eval_heldout.json
│   ├── rag_heldout_split.json  sim_eval.json  textclf_ablation.json  textclf_eval.json
│   └── textclf_eval_llm.json
├── src/
│   └── cityops/
│       ├── __init__.py           # empty: marks the folder as a Python package
│       ├── config.py             # paths, dataset id, field lists, splits, thresholds, .env loader
│       ├── ingest.py             # Socrata API → raw Parquet with manifests
│       ├── silver.py             # raw Parquet → cleaned DuckDB table silver_requests
│       ├── taxonomy.csv          # 141 (agency, problem type) → 22 categories
│       ├── features.py           # point-in-time model features (DuckDB SQL)
│       ├── metrics.py            # allow-listed, parameterised analytics queries
│       ├── baselines.py          # routing + duration baselines on a chronological split
│       ├── duration.py           # HistGradientBoosting P50 + SLA-risk models
│       ├── anomaly.py            # duplicates, weekly EWMA hotspots, spike-injection eval
│       ├── priority.py           # P1/P2/P3 tier rule with reasons
│       ├── sim.py                # queue replay simulator (FIFO / tiered / deadline)
│       ├── workflow.py           # SQLite ticket state machine + append-only audit log
│       ├── llm.py                # Gemini REST client: JSON output, retries, disk cache, number check
│       ├── textclf.py            # synthetic complaint text + TF-IDF/logistic-regression classifier
│       ├── assistant.py          # question → one allow-listed metric function
│       ├── summary.py            # weekly briefing: SQL facts → template or checked Gemini prose
│       ├── rag.py                # hybrid retrieval over the Mayor's Management Report PDF
│       ├── api.py                # FastAPI application (all HTTP endpoints + static web files)
│       └── export_demo.py        # aggregate-only JSON for demo/
├── tests/                        # 17 files, 103 tests, no network
│   ├── conftest.py  test_anomaly.py  test_api.py  test_assistant.py  test_config.py
│   ├── test_duration.py  test_export_demo.py  test_features.py  test_ingest.py  test_llm.py
│   ├── test_metrics_baselines.py  test_priority.py  test_rag.py  test_silver.py  test_sim.py
│   └── test_textclf.py  test_workflow.py
└── web/                          # browser frontend served by FastAPI at "/" (no build step)
    ├── index.html  app.js  app.css  charts.js  map.js  util.js  favicon.svg
```

---

## 2. File inventory and inspection status

Legend. **Type:** Core = core implementation; Support = supporting implementation; Config; Test; Doc; Data = data or assets; Gen = generated; Dep = dependency definition; Deploy = deployment or infrastructure. **Inspected:** Full = every line read; Partial = structure and key sections read; Meta = metadata or sample only. **Importance:** H / M / L.

### 2.1 Source code (`src/cityops/`)

| File | Type | Lines | Purpose | Inspected | Importance | Report coverage |
|---|---|---:|---|---|---|---|
| `__init__.py` | Core | 0 | Marks `cityops` as a package | Full | L | §4 (package note) |
| `config.py` | Core | 100 | Settings, field lists, splits, thresholds, `.env` loader, `read_reports()` | Full | H | §4.1.1 |
| `ingest.py` | Core | 213 | Socrata backfill/incremental, retries, reconciliation, manifests | Full | H | §4.1.2 |
| `silver.py` | Core | 131 | Dedupe, NULL normalisation, UTC, quality flags, taxonomy join | Full | H | §4.1.3 |
| `taxonomy.csv` | Data | 142 | 141 (agency, type) → category rows | Full | M | §4.1.3 |
| `features.py` | Core | 72 | Point-in-time backlog and volume features | Full | H | §4.1.4 |
| `metrics.py` | Core | 223 | Allow-listed analytics, routing baseline, benchmark, grid | Full | H | §4.1.5 |
| `baselines.py` | Core | 178 | `prf()`, routing + duration baselines, chronological eval | Full | H | §4.1.6 |
| `duration.py` | Core | 196 | HGB P50 + SLA-risk models, ECE, scoring, model cache | Full | H | §4.1.7 |
| `anomaly.py` | Core | 123 | Duplicates, EWMA z-scores, spike injection | Full | H | §4.1.8 |
| `priority.py` | Core | 44 | Tier rule, recent-hotspot lookup, category lookup | Full | H | §4.1.9 |
| `sim.py` | Core | 148 | Heap-based queue replay simulator | Full | M | §4.1.10 |
| `workflow.py` | Core | 150 | SQLite state machine, audit triggers, migrations | Full | H | §4.1.11 |
| `llm.py` | Core | 117 | Gemini client, cache, retries, `unsupported_numbers()` | Full | H | §4.1.12 |
| `textclf.py` | Core | 249 | Class list, synthetic text, TF-IDF + LR, evaluation | Full | M | §4.1.13 |
| `assistant.py` | Core | 305 | Tool registry, Pydantic args, keyword + Gemini routers | Full | H | §4.1.14 |
| `summary.py` | Core | 77 | Facts, template, Gemini prose with number check | Full | M | §4.1.15 |
| `rag.py` | Core | 295 | PDF extraction, chunking, hybrid scoring, answers, eval | Full | H | §4.1.16 |
| `api.py` | Core | 321 | FastAPI routes, dependencies, middleware, static mount | Full | H | §4.1.17 |
| `export_demo.py` | Support | 45 | Aggregate-only demo export | Full | L | §4.1.18 |

### 2.2 Frontend (`web/`, `demo/`)

| File | Type | Size | Purpose | Inspected | Importance | Report coverage |
|---|---|---:|---|---|---|---|
| `web/index.html` | Core | 40 lines | Shell page: nav rail, `<main id="view">`, loads MapLibre + `app.js` | Full | M | §4.1.19 |
| `web/util.js` | Core | 140 lines | Safe DOM builder `el()`, `api()` fetch wrapper, formatting, table, tooltip | Full | M | §4.1.19 |
| `web/map.js` | Core | 220 lines | MapLibre home map, themed tiles, ~1 km grid layer | Full | M | §4.1.19 |
| `web/charts.js` | Support | 140 lines | Dependency-free SVG line/bar/stack charts | Partial (exports + line chart) | L | §4.1.19 |
| `web/app.js` | Core | 756 lines (62 KB) | Hash router, six pages, all API calls | Partial (structure, router, triage page, every `api()` call) | M | §4.1.19 |
| `web/app.css` | Support | 283 lines (23 KB) | Styling, dark/light themes | Meta (size, role) | L | §4.1.19 |
| `web/favicon.svg` | Data | 1 line | Grid logo | Full | L | Audit only |
| `demo/index.html` | Support | 296 lines | Static demo, reads `data.json` with `fetch` | Partial (tags, fetch) | L | §4.1.18 |
| `demo/data.json` | Gen | 115 KB | Aggregates + reports for the demo | Meta | L | §4.1.18 |

### 2.3 Tests (`tests/`)

| File | Tests | What it covers | Inspected | Report coverage |
|---|---:|---|---|---|
| `conftest.py` | fixture | `row()`, `write_raw()`, `fixture_rows()`, `silver_db` fixture (tiny raw → silver, monkeypatched paths) | Full | §7 |
| `test_anomaly.py` | 3 | EWMA uses only past weeks; spike-eval recall; weekly grid completeness | Full | §7 |
| `test_api.py` | 7 | Health, snapshot, volume allow-list, triage, 503/404 paths, hotspots, cache header, grid | Full | §7 |
| `test_assistant.py` | 12 (incl. 4 parametrised) | Keyword routing, refusals, malicious LLM routes, number check, summary, API | Full | §7 |
| `test_config.py` | 2 | `.env` parsing; one report list | Full | §7 |
| `test_duration.py` | 5 | Model beats weak baseline; batch scoring; ECE; censoring labels | Full | §7 |
| `test_export_demo.py` | 1 | Demo export contains no request-level fields | Full | §7 |
| `test_features.py` | 4 | Strictly-earlier events; later rows do not change earlier features; forbidden features | Full | §7 |
| `test_ingest.py` | 6 | Paging, reconciliation, resume, schema drift, 429 retry, SoQL injection, watermark | Full | §7 |
| `test_llm.py` | 4 | Parse + cache, retry, give-up, error cases | Full | §7 |
| `test_metrics_baselines.py` | 11 | Allow-list, counts, routing triage flag, benchmark back-off, `prf` vs sklearn, split checks | Full | §7 |
| `test_priority.py` | 2 | Tier rule; complete-prior-week hotspot | Full | §7 |
| `test_rag.py` | 17 (incl. parametrised) | Hybrid retrieval, chunking, page finder, refusal, Gemini checks, injection delimiting, API, eval | Full | §7 |
| `test_silver.py` | 10 | Row count, every quality flag, date_only, taxonomy, dedupe, DST, NULLs, idempotency | Full | §7 |
| `test_sim.py` | 3 | Policy ordering, weighted breaches, idle capacity not banked | Full | §7 |
| `test_textclf.py` | 5 | Deterministic templates, class build, Gemini output validation, train/predict/API, CSV header | Full | §7 |
| `test_workflow.py` | 11 | Happy path, rules, stale moves, audit immutability, API flow, priority order, concurrency, migration | Full | §7 |

Total collected by pytest: **103 tests**.

### 2.4 Evaluation sets and scripts (`evals/`)

| File | Type | Rows | Purpose | Inspected | Report coverage |
|---|---|---:|---|---|---|
| `evals/README.md` | Doc | 91 lines | Provenance, rules, scoring definitions | Full | §6, §7 |
| `evals/run_extra.py` | Support | 234 lines | Split evals, LLM-set scoring, ablation, RAG split, per-agency duration | Full | §4.1.20 |
| `evals/assistant_golden.jsonl` | Data | 82 | Router golden questions (first 50 in-sample, 32 added 4 Dec) | Meta (format + count) | §6 |
| `evals/handwritten_complaints.csv` | Data | 186 + header | Trusted text-classifier test set | Meta | §6 |
| `evals/llm_complaints.csv` | Data | 117 + header | Untrusted LLM-written comparison set | Meta | §6 |
| `evals/rag_questions.jsonl` | Data | 54 (106 lines incl. blanks) | RAG calibration set (tuned on) | Meta | §6 |
| `evals/rag_heldout.jsonl` | Data | 170 | RAG held-out test set | Meta | §6 |

### 2.5 Reports (`reports/`, generated evaluation outputs)

All 15 files were parsed and summarised (headline numbers read programmatically; nested per-class tables skimmed). Covered in §6 of the main report.

| File | Producer | Key content |
|---|---|---|
| `baseline_eval.json` | `python -m cityops.baselines` | Routing accuracy 0.9951, macro-F1 0.9215; duration baseline MAE 0.81 (train 2022–23) |
| `duration_eval.json` | `python -m cityops.duration` | Test P50 MAE 0.7480 vs 0.7839; SLA AUC 0.7060 vs 0.4825 |
| `duration_by_agency.json` | `evals/run_extra.py duration-agency` | Per-agency MAE; NYPD-only refit |
| `anomaly_eval.json` | `python -m cityops.anomaly` | Duplicate share 0.3258; recall at 1% FAR |
| `sim_eval.json` | `python -m cityops.sim` | March 2025 replay, 281,284 tickets |
| `textclf_eval.json`, `textclf_eval_llm.json`, `textclf_ablation.json` | `textclf train`, `run_extra.py` | Trusted 186-row scores, LLM-set scores, training variants |
| `assistant_eval_*.json`, `assistant_split_*.json` | `assistant eval`, `run_extra.py assistant` | Router accuracy, original vs added questions |
| `rag_eval.json`, `rag_eval_heldout.json`, `rag_heldout_split.json` | `rag eval`, `run_extra.py rag-split` | hit@k, fact recall, refusals |

### 2.6 Configuration, dependencies, deployment

| File | Type | Purpose | Inspected | Report coverage |
|---|---|---|---|---|
| `pyproject.toml` | Dep/Config | Package, 9 pinned runtime deps, dev extras, pytest + ruff config | Full | §3, §4.2 |
| `requirements-lock.txt` | Dep | 69 exact package versions | Full | §3 |
| `.env.example` | Config | `SOCRATA_APP_TOKEN`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `CITYOPS_DATA_DIR` | Full | §13 |
| `.env` | Config (local, ignored) | Real values. **Only the key names were read**; values were redacted during inspection | Keys only | §9.2 |
| `.gitignore`, `.dockerignore` | Config | Exclusions | Full | §4.2 |
| `Dockerfile` | Deploy | Image build | Full | §4.2, §2.3 |
| `compose.yaml` | Deploy | Local stack | Full | §4.2, §2.3 |
| `.github/workflows/ci.yml` | Deploy | CI | Full | §4.2, §7 |
| `.vscode/settings.json` | Config (untracked) | Editor setting | Full | Audit only |

### 2.7 Documentation

| File | Inspected | Notes |
|---|---|---|
| `README.md` | Full | Primary overview and results table |
| `first_master_cityops_plan.md` | Full (all 873 lines) | Primary evidence for documented decisions (§1.2 decision table), phases, measured results (§13.1) |
| `docs/model_cards.md` | Full | Model-level numbers and limits |
| `docs/data_semantics.md` | Full | Data meaning, quality-flag shares, eligibility |
| `docs/GUIDE.md` | Partial (headings and structure) | Run/evaluate guide; overlaps README and EXECUTION.md |
| `EXECUTION.md` | Full | Owner's execution guide |
| `HANDOFF.md` (ignored) | Partial (Done, Needs owner, Gotchas) | Evidence for challenges and gotchas |

### 2.8 Local generated artifacts (ignored by git)

| Item | Inspection | Finding |
|---|---|---|
| `data/cityops.duckdb` (2.49 GB) | Read-only connection: table list, row counts, column names | Tables: `silver_requests` (16,846,374 rows, 24 cols), `features` (16,846,374, 18 cols), `anomalies` (3,199, 8 cols), `taxonomy` (141), `snapshot_info` (1) |
| `data/ops.sqlite` (57 KB) | Read-only connection: schema, counts, pragmas | `user_version` 2; tables `tickets` (55 rows: 54 Suggested, 1 Rejected), `audit` (111 rows); triggers `audit_no_update`, `audit_no_delete`; **`journal_mode` = `delete`, not WAL** at audit time (limitation L9; fixed afterwards, file now `wal`) |
| `data/raw/` | Folder listing | 58 `month=YYYY-MM` folders (2022-01 … 2026-10) |
| `data/models/` | Listing | `duration-hgb-v1.joblib` (3.2 MB), `textclf-tfidf-lr-v1.joblib` (9.9 MB), `embed/` (bge-small ONNX cache). Model files were **not** unpickled during the audit |
| `data/rag/` | Listing | `2026_mmr.pdf` (16.5 MB), `index.joblib` (32 MB), `archive/` with 2024 and 2025 MMR PDFs |
| `data/synthetic/` | Listing | `classes.json`, `template.csv` (1.1 MB), `gemini.csv` (0.6 MB) |
| `data/llm_cache/` | File count | 800 cached Gemini responses |
| `data/smoke_eval.json` | First 500 bytes | Early smoke run, snapshot `ccb3137c23a9`, 603,661 rows (Jan–Feb 2025) |

---

## 3. Main execution dependencies (who imports whom)

```text
config  ◄── every module
ingest      ─► config
silver      ─► config (+ taxonomy.csv via importlib.resources)
features    ─► config
metrics     ─► (duckdb only)
baselines   ─► config, metrics
duration    ─► config, baselines (SEGMENT_CTES…), metrics
anomaly     ─► config
priority    ─► config
sim         ─► config, duration, priority, metrics
workflow    ─► (sqlite3 only)
llm         ─► config
textclf     ─► config, llm, baselines.prf, duration.ece
assistant   ─► config, llm, metrics
summary     ─► llm, metrics
rag         ─► config, llm (+ fastembed, pypdf lazily)
export_demo ─► config, metrics, summary
api         ─► assistant, config, duration, llm, metrics, priority, rag, summary, textclf, workflow
evals/run_extra.py ─► assistant, config, rag, textclf, duration
web/app.js  ─► web/util.js, web/charts.js, web/map.js ─► HTTP /api/v1/*
```

Pipeline order (each step reads the previous step's output):

```text
ingest → silver → features → baselines → duration → anomaly → sim
                                  textclf classes → generate → train
                                  rag index
api (serves everything above) → web/
export_demo → demo/
```

---

## 4. Evidence gaps and files not fully inspected

| Item | Limitation | Effect on the report |
|---|---|---|
| `web/app.js` | Read the router, triage page, assistant examples, evaluation helpers and every `api()` call; the analytics, quality and models page rendering code (~400 lines of DOM building) was skimmed, not read line by line | Frontend explanation is structural; page-level rendering details are summarised |
| `web/app.css` | Not read line by line | Styling is not discussed beyond its role |
| `web/charts.js` | Read the exports and line chart; bar/stack charts skimmed | Charts described at function level |
| `demo/index.html` | Read tags and data loading only | Demo described at a high level |
| `docs/GUIDE.md` | Headings and structure only | Its content overlaps README and EXECUTION.md, which were read in full |
| `data/*.joblib` model files | Not unpickled (unpickling executes code; not needed for the audit) | Model contents are described from the code that builds them |
| `data/cityops.duckdb` | Only metadata queries were run | No new statistics were computed; all numbers come from `reports/` and docs |
| `evals/*.jsonl`, `*.csv` | Format and row counts checked; rows not individually reviewed | Labels are not re-verified by this audit |
| `data/llm_cache/` | Count only | Prompt/response contents not reviewed |
| Git history | 26 commits read (subjects and bodies) | Used as the main evidence for historical challenges |
| Live services (Socrata, Gemini, OpenFreeMap) | Not called during the audit | No live-behaviour claims are made beyond what docs and commits record |
| Web UI in a browser | Not launched during the audit | UI behaviour is described from code, not from a live session |

## 5. Documentation inconsistencies found during the audit

These are not code bugs; they are places where two documents give different numbers or descriptions. Each one is explained in the main report.

| Where | Inconsistency | Explanation |
|---|---|---|
| README results table vs `EXECUTION.md` | Assistant router: README shows 0.85 Gemini / 1.00 keyword (50 questions) and 0.77 / 0.81 (32 added); EXECUTION.md shows 0.92 keyword / 0.82 Gemini "all 82" | Both are correct: `reports/assistant_split_*.json` has `original` (50), `added` (32) and `all` (82) |
| `docs/model_cards.md` vs README | RAG held-out hit@1/3/5 0.716/0.879/0.897 vs 0.73/0.90/0.91 | Model card uses the first 128 questions; README uses all 170 (`rag_heldout_split.json` vs `rag_eval_heldout.json`) |
| `baseline_eval.json` vs `duration_eval.json` | Duration baseline MAE 0.81 vs 0.7839 | Different training windows (2022–2023 vs 2022–2024 refit) and different test rows (all 3.43 M valid rows vs a 1 M hash sample) |
| `EXECUTION.md` | Mentions "the API and UI" and "feature tables" (plural) | The Streamlit UI was removed on 5 Dec 2026; `features.py` writes one table, `features` |
| `first_master_cityops_plan.md` §2.4 | Still lists `ui/app.py` (Streamlit) in the layout | Layout section predates the 5 Dec 2026 switch to `web/` |
| `HANDOFF.md` (ignored) | Mentions Streamlit commands and port 8501 | Written 4 Dec, before the Streamlit UI was removed |
