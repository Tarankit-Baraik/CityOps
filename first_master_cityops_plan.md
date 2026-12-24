# CityOps AI — First Master Plan

**Document type:** Product strategy, requirements, technical design and execution handbook (single project)
**Version:** 1.0 (merge of *Applied AI Portfolio: Engineering Specifications v1.0 — CityOps sections* and *sonnet_claude_idea*)
**Prepared:** 27 November 2026
**Primary career target:** Applied AI / GenAI Engineer / LLM Application Engineer
**Secondary career target:** AI Solutions Engineer / AI in Business
**Operating constraint:** Public, reputable data; no paid APIs, datasets or models (LLM = Google AI Studio **free tier**, decided 27 Nov 2026); locally executable. **Offline only** (owner decision, 27 Nov 2026): no public hosting; a demo video is recorded after the project ends.
**Build order rule:** Core and functional parts first (data → metrics → baselines → models → workflow). UI polish, LLM features and hosting come after the core works and is tested.

---

# 0. Executive direction

| Project | Real problem | Main engineering signal | Business value demonstrated |
|---|---|---|---|
| **CityOps AI** | Triage and monitor large volumes of municipal service requests | Large-scale data engineering, applied ML, geospatial analysis, leakage-controlled evaluation and operational decision support | Better service-request routing, workload and SLA-risk visibility, hotspot detection |

## 0.1 What this project must prove

By the end, CityOps must prove that the developer can:

1. Identify a real operational problem and define a narrow, testable product scope.
2. Acquire and process legitimate public data (23M+ rows) with reproducible pipelines.
3. Decide where conventional code, SQL, ML, retrieval and LLMs are each appropriate.
4. Build a maintainable backend and UI with explicit API contracts.
5. Evaluate models and LLM behaviour against verified test data.
6. Prevent target leakage and evaluate on realistic future (temporal) cases.
7. Handle untrusted text, bounded tool execution and auditability.
8. Provide a reproducible local execution path (offline only; no hosting).
9. Explain limitations, failure modes, costs and measurable value honestly.

## 0.2 What this project is not

- Not a generic chat-with-data application.
- Not a collection of notebooks presented as a production system.
- Not an autonomous system that takes consequential actions without human approval.
- Not connected to NYC internal systems; no claim of affiliation with NYC government.
- No claim of real-world savings or faster city resolution from a simulation or offline benchmark.
- No LLM where deterministic code, SQL or a conventional model is more reliable.
- Not an emergency service. The UI states: "311 is non-emergency. Call 911 for emergencies."

## 0.3 Scope discipline

Build in vertical slices. Complete one usable workflow before adding features.

**Required (core):** ingestion, data validation, quality flags, metric layer, baselines, one routing workflow, one duration/SLA-risk workflow, persistence with audit log, API, minimal UI, tests, evaluation, documentation.

**Optional, only after the core works:** text classifier on synthetic narratives, assistant, RAG, queue simulator, anomaly detection beyond the baseline, Docker, multi-agent orchestration, extra models. (Next.js UI and public hosting dropped: offline only.)

A project is advanced because it handles real constraints and sound engineering decisions, not because it contains many frameworks.

---

# 1. Source document analysis

Two documents were merged. This section records what each contributed, where they conflicted, and what was verified against the live API on 27 November 2026.

## 1.1 What each document contributes

| Document | Strengths | Weaknesses |
|---|---|---|
| **Engineering Specifications (CityOps §4 + shared §0, §1, §5–§12)** | Clear product boundary, leakage policy, security/threat model, testing pyramid, definition of done, honest zero-cost/hosting policy, domain model and API surface | Generic stack (Next.js, PostgreSQL, pgvector, Docker) sized for three projects, not one; assumes user-entered request text exists; duration section is thin on censoring mechanics; no priority or workflow state design |
| **sonnet_claude_idea** | Concrete data traps (no citizen text, deterministic routing, schema drift, bad timestamps, censoring), three-way SLA distinction, metric-layer assistant, landmark censoring, priority tiers, replay simulator, evaluation scorecard, phase exit criteria | Some numbers stale or wrong (see §1.3); implies paid LLM calls (conflicts with no-paid-API constraint); proposes full 23M backfill and many techniques (ST-DBSCAN, transformer fine-tune, RAG, simulator) without a core-first order |

## 1.2 Conflicts and decisions

| Topic | Specifications | sonnet_claude_idea | Decision (and why) |
|---|---|---|---|
| LLM runtime | Local (Ollama / llama.cpp), no paid API | "LLM calls" (hosted implied) | **Google AI Studio free-tier Gemini API** (owner decision, 27 Nov 2026; replaces the earlier local-Ollama choice). Still zero cost. One function (`llm.py`), disk-cached, every LLM feature keeps a non-LLM mode, and CI never calls the API. Free-tier content may be used by Google, so only public or synthetic text is sent. |
| UI | Next.js + TypeScript on Vercel | Streamlit | **No UI until the API core works; then Streamlit.** Hosting is optional, Streamlit is pure Python and fastest to a usable workflow. If hosting becomes a real goal, build Next.js against the same FastAPI contract and retire Streamlit (one UI at a time). |
| Workflow store | PostgreSQL | SQLite | **SQLite.** Single-user, local, transactional, zero ops. Move to PostgreSQL only if a hosted multi-user backend is built. |
| Analytics store | DuckDB + Parquet | DuckDB + Parquet | **DuckDB + Parquet** (agreed). DuckDB is a poor fit for concurrent transactional writes, which is why ticket state lives in SQLite. |
| Vector search | pgvector | Local embeddings + keyword | **No vector DB.** The RAG corpus is a few thousand chunks; brute-force cosine in NumPy plus keyword search is enough. |
| Gradient boosting | scikit-learn; LightGBM only if justified | LightGBM | **scikit-learn `HistGradientBoosting*` first** (supports quantile loss, already installed). Add LightGBM only if a measured speed or quality gap justifies it. |
| Data volume | Sample first (bounded period, few categories) | Full ~23M backfill | **Staged:** one month for pipeline development → 2022-01..2026 current (all categories, selected columns) → full 2020+ backfill only if needed. |
| Snapshots vs upsert | Immutable snapshots for experiments | `:updated_at` watermark + upsert on `unique_key` | **Both, layered:** raw landings are append-only and immutable; silver = latest version of each `unique_key` as of a snapshot id; every experiment pins a snapshot id. |
| Routing from text | User-entered description, TF-IDF + LR | No citizen text exists → synthetic narratives + hand-written test set | **Merged:** structured-field routing baseline first (core); synthetic-text classifier later, evaluated only on a hand-written set. |
| Duration | Median baselines; survival optional; never say "late" without a defined SLA | Quantiles, exceedance probability, landmark censoring, three SLA labels | **Merged:** three labelled duration concepts, segment-median baseline, quantile model, exceedance classifier, landmark approach for open tickets. |
| Temporal split | Train 2020–2023 / val 2024 / test 2025 / monitor 2026 | Rolling temporal split | **Train 2022–2023 / validate 2024 / test 2025 / monitor 2026.** 2020–2021 is a COVID-distorted regime; excluded from training but used for anomaly known-event checks. |
| Hotspots | Aggregation; clustering only for a defined question | Duplicates, ST-DBSCAN, STL/NB baselines, EWMA/CUSUM, spike injection | **Duplicates + community-district × category weekly baseline with EWMA first.** ST-DBSCAN and H3 maps are stretch. |
| Priority | Not specified | Tiers P1–P3 with reasons | **Tiers from config**, evaluated by simulation, never presented as a learned "priority score". |
| Workflow | V1: simulated queue + human-approved assignment | State machine + audit log + replay simulator | **State machine and audit log are core** (Phase 6); replay simulator is later (Phase 10). |
| Repo layout | Layered `domain/application/infrastructure` | `ingest/ sql/ features/ models/ …` | **One flat package** `src/cityops/` with one module per concern. Split into layers only when a module grows past ~400 lines or gets a second implementation. No empty folders. |
| Orchestration | Plain Python; LangGraph only if needed | Skip dbt, Dagster, Kafka, Great Expectations | **Plain Python + SQL** (agreed). |
| Docker / CI | Required | GitHub Actions | **CI early (Phase 3), Docker in Phase 11.** A venv path is enough until productization. |

## 1.3 Verified facts and corrections (live API probe, 27 November 2026)

| Claim | Source doc | Verified value | Status |
|---|---|---|---|
| ~23.3M rows | Specs | `count(*)` = **23,278,689** | Confirmed |
| 44 columns | Specs | 44 fields + 4 `:@computed_region_*` columns | Confirmed |
| Date range | — | `created_date` 2020-01-01 → 2026-11-25 | New |
| Label rename, API names unchanged | Both | Label "Problem (formerly Complaint Type)" → field `complaint_type`; "Problem Detail (formerly Descriptor)" → field `descriptor` | Confirmed |
| New fields | sonnet | `council_district`, `police_precinct`, `descriptor_2` (label "Additional Details") exist | Confirmed |
| No citizen free text | sonnet | `descriptor_2` holds coded values ("N/A", "NO HEAT", "MICE" …), 10.29M non-null; no narrative field | Confirmed → synthetic text needed for a text classifier |
| SODA caps responses at 50,000 rows | sonnet | `$limit=60000` returned 60,000 rows on this endpoint | **Refuted.** Still page at 50,000 for memory and retry reasons. |
| `:updated_at` selectable | sonnet | Works; the star must come first: `$select=*,:updated_at` | Confirmed |
| `:updated_at` watermark is cheap | sonnet (implied) | 628,630 rows had `:updated_at` > 26 Nov 2026 00:00; 477,713 of them were created before Oct 2026 (daily loads touch old tickets in bulk) | **Caveat:** incremental pulls are ~600k rows/day; alternative is re-pulling the trailing N months |
| 12,450 closed-before-created (2022–23) | sonnet | **12,464** | Confirmed (live data drifts slightly) |
| 163,720 identical created/closed (2022–23) | sonnet | **161,953** | Approximately confirmed |
| Open tickets (2022–23) | — | 87,032 with null `closed_date` | New |
| Agency shares 2022–23: NYPD 43%, HPD 21%, DSNY 10%, DOT 7%, DEP 5%, Parks 4% | sonnet | 43.4%, 21.1%, 9.5%, 6.8%, 5.3%, DPR 3.7% (of 6,394,683) | Confirmed |
| ~210 problem types | sonnet | **276** distinct `complaint_type` (2020+) | Corrected |
| Record month = Aug 2020 (348,463) | sonnet | Aug 2020 = 348,463, but **Jan 2026 = 348,558** is now the highest | Corrected — Aug 2020 is still a valid anomaly test |
| DOT pothole close time 1.99 → 4 days (FY2026) | sonnet | Not verified | Verify against the MMR before citing |
| ~1,000 requests/hour per app token | sonnet | Not verified | Check Socrata docs; use an app token regardless |
| Mid-2020 fireworks surge, Isaias (Aug 2020), Ida (Sep 2021) | sonnet | Dates correct | Verify visibility in data in Phase 8 |
| Routing ≈ deterministic from problem type | sonnet | Smoke run (train Jan 2025 → test Feb 2025, snapshot `ccb3137c23a9`, 603,661 rows): majority baseline accuracy 0.9966, macro-F1 0.984; "Encampment" splits NYPD 72% / DHS 28% | Confirmed → evaluate on boundary cases, not headline accuracy |
| Midnight closures are a quality issue | sonnet | DOB: 88.6% of Jan–Feb 2025 closures at exactly 00:00:00 (date-only), 0% `valid`; DSNY 3.2%; NYPD 0% | **Refined:** the midnight rule must be decided per agency (date-precision agencies need day-level durations, not exclusion) |

Rule: any number used in the README, résumé or UI must be re-measured from the pinned snapshot, never copied from this table or from a third-party study.

---

# 2. Engineering standards

## 2.1 Technology stack

| Layer | Choice | Why |
|---|---|---|
| Language | Python 3.12 | Data engineering, ML, API, LLM integration |
| Environment | `venv` + `pip` with pinned `pyproject.toml` (switch to `uv` when installed) | Reproducible, no extra tool needed |
| Analytics | DuckDB + Parquet (PyArrow) | Fast local analytics over millions of rows |
| Workflow store | SQLite (stdlib `sqlite3`) | Ticket state + append-only audit log; transactional |
| Validation | Pydantic (API) + explicit SQL assertions (data) | Schema checks without extra frameworks |
| ML | scikit-learn (LR, HistGradientBoosting with quantile loss); LightGBM only if justified | Strong tabular baselines, no extra dependency |
| Geo | Community district, borough, police precinct from the data; H3 later for maps | No dependency until a map needs it |
| Embeddings | Local sentence-transformers model (Phase 9+) | No paid API |
| LLM | Gemini via Google AI Studio free tier, Interactions REST API (`POST https://generativelanguage.googleapis.com/v1beta/interactions`, header `x-goog-api-key`, JSON output via `response_format`), default model `gemini-3.5-flash-lite`, called with `httpx` (no SDK) | Zero cost; non-LLM mode always available |
| API | FastAPI | Typed contracts, OpenAPI docs |
| UI | Streamlit (core); Next.js + TypeScript only if hosting becomes a goal | Fastest usable UI; hosting optional |
| Tests | pytest + FastAPI TestClient + `httpx.MockTransport` | Unit, contract, pipeline and API tests |
| CI | GitHub Actions | Lint + tests on small fixtures |
| Containers | Docker + Docker Compose (Phase 11) | Reproducible full stack for reviewers |
| Observability | Python `logging` (structured); OpenTelemetry only if hosted | Enough for local |

Skip until a concrete need appears: dbt, Dagster, Airflow, Kafka, Great Expectations, LangChain/LangGraph, pgvector, Kubernetes.

### Model selection rules

For every model record: exact model ID and API revision (`gemini-3.5-flash-lite`, `Api-Revision: 2026-05-20`), terms of use, whether inputs are used for training (free tier: yes), the free-tier rate limits as shown in AI Studio on the day of use, benchmark result on this project's evaluation set, and latency. For local models (embeddings): name and revision, license, memory use. Model IDs get retired (e.g. Google routes `gemini-2.5-flash` to `gemini-3.5-flash-lite` on 1 Dec 2026), so the model ID lives in `GEMINI_MODEL` and every cached output stores the model that produced it. If no key is set, the **non-LLM mode** (rules, keyword routing, deterministic templates) is the shipped behaviour. A paid key is never required.

### Gemini key handling

- The owner creates the key in Google AI Studio and puts it in `.env` (`GEMINI_API_KEY=...`); `.env` is gitignored, `.env.example` holds a dummy value.
- The key is sent only in the `x-goog-api-key` header, never logged, never cached, never placed in a URL or a `NEXT_PUBLIC_*` variable.
- Never send to Gemini: the hand-written evaluation set, secrets, or anything not already public or synthetic.

### Licensing

Follow NYC Open Data terms of use. Record attribution for NYC 311 data, the Mayor's Management Report and any model weights. Do not redistribute weights or third-party code unless the license permits it.

## 2.2 Software engineering principles

1. **Simple beats complex.** Choose the smallest design that satisfies the requirement.
2. **One canonical path.** No silent fallbacks that hide configuration errors.
3. **Fail fast.** Validate configuration, schema and dependencies at startup or ingestion.
4. **Separation of concerns.** Data access, rules, models and HTTP transport stay in separate modules.
5. **Deterministic core.** Business rules, calculations, permissions and DB updates are ordinary code.
6. **LLMs are bounded.** Language interpretation and prose only; never arithmetic, authorization or raw SQL.
7. **No speculative abstraction.** No interfaces or factories before a second real implementation exists.
8. **Small commits.** One logical change per commit; the project stays runnable.
9. **Test each slice** as it is built.
10. **Reproducibility.** Pinned dependencies, snapshot ids, fixed seeds, documented commands.
11. **Traceability.** Every result traces to snapshot id, code version, model/rule version and run time.
12. **Explicit failure states.** Distinguish invalid input, missing evidence, upstream API failure, model timeout and authorization failure.
13. **Hypothesis first.** Before each experiment write the hypothesis and the evidence needed; change one variable at a time; refactor only after behaviour is stable.

## 2.3 Architecture guidance

Use classes only where an object has real state or dependencies (for example the ticket workflow). Use pure functions for normalization, features and scoring. Keep SQL in `.sql` files or module-level constants, always parameterized.

Domain concepts: `ServiceRequest`, `Agency`, `Area`, `TriageRecommendation`, `ResolutionEstimate`, `Ticket`, `AuditEvent`.

## 2.4 Repository layout

Repository name: `cityops-ai`.

```text
cityops-ai/
├── src/cityops/
│   ├── config.py        # paths, dataset id, field lists, split dates
│   ├── ingest.py        # Socrata client, monthly backfill, incremental, manifests
│   ├── silver.py        # DuckDB normalization, dedupe, quality flags, taxonomy join
│   ├── taxonomy.csv     # versioned problem -> canonical category map
│   ├── metrics.py       # metric layer: parameterized, tested SQL functions
│   ├── baselines.py     # routing + duration baselines, temporal evaluation
│   ├── features.py      # point-in-time features (Phase 5)
│   ├── duration.py      # quantile + exceedance models (Phase 5)
│   ├── workflow.py      # ticket state machine + audit log, SQLite (Phase 6)
│   ├── textclf.py       # synthetic-text classifier (Phase 7)
│   ├── anomaly.py       # duplicates, baselines, EWMA (Phase 8)
│   ├── assistant.py     # function selection over metric layer (Phase 9)
│   ├── rag.py           # MMR / 311 page retrieval (Phase 9)
│   ├── sim.py           # replay simulator (Phase 10)
│   └── api.py           # FastAPI app
├── ui/app.py            # Streamlit (Phase 6)
├── data/                # gitignored: raw/, silver/, cityops.duckdb, ops.sqlite
├── reports/             # evaluation JSON + markdown (committed, small)
├── tests/
├── docs/                # data_semantics.md, model cards, decisions/
├── pyproject.toml
├── .env.example
├── .gitignore
└── README.md
```

Modules appear only when their phase starts. No empty folders.

## 2.5 Definition of done (per feature)

- Input validation exists.
- Error paths are handled.
- Unit and integration tests pass.
- Logs are useful and contain no secrets or raw request text.
- Schema changes are migrated (SQLite: versioned `CREATE TABLE IF NOT EXISTS` + `user_version`).
- The feature is documented.
- A user can operate it through the UI or documented API.
- Its limitations are known and written down.

## 2.6 Git and GitHub rules

- **Do not add `Co-Authored-By: Claude …` trailers** to any commit message.
- **Do not add "Generated with Claude Code"** or any Claude/AI-assistant attribution to pull request descriptions, merge commits, release notes, or files uploaded or edited on GitHub.
- The repository owner is the sole author of every commit, pull request, merge and file upload.
- Use Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`), one logical change per commit.
- Work on feature branches; merge to `main` through a pull request once CI passes.
- Never commit `.env`, tokens, `data/`, model weights or local databases.

---

# 3. Product definition

## 3.1 Product introduction

**Name:** CityOps AI
**Category:** Civic operations / service management / applied ML
**Primary users:** service-request dispatcher, operations supervisor, operations analyst or department manager
**Core objective:** Help operations teams route, prioritize and monitor service requests using historical public NYC 311 data, with every recommendation explained and approved by a human.

### Real-world problem

Municipal 311 systems receive requests about potholes, sanitation, street conditions, noise, water and housing. Operations teams must route requests, estimate workload, watch backlog and SLA risk, and find where unresolved demand concentrates. CityOps demonstrates the lifecycle from public service-request data to triage recommendations and operational insight.

### Product boundary

An **offline research and decision-support prototype** based on NYC 311 data. It does not connect to NYC dispatch systems, does not submit real requests, and does not claim its recommendations change city outcomes.

## 3.2 Users and jobs to be done

| User | Job to be done |
|---|---|
| Dispatcher | Approve or correct the suggested agency/category for a new request |
| Supervisor | Watch SLA risk, escalations and growing clusters |
| Operations analyst | Find categories and areas with rising backlog or volume |
| Department manager | Understand historical workload and resolution patterns |
| City planning analyst | Investigate repeated service issues across neighbourhoods |

## 3.3 Three kinds of duration (labelled separately everywhere)

| Concept | Source | Label in product |
|---|---|---|
| Official target | Published agency documents (Mayor's Management Report) | "Published target" — only where one exists |
| Historical expected duration | P50/P75/P90 of valid closed durations, trailing 12 months, per segment | "Historical benchmark" |
| Assumed SLA threshold | Config value, e.g. the segment's P90 | "Simulated SLA (assumption)" |

Official targets are often not comparable to 311 closure times. Example: the MMR pothole metric is average days to close a pothole *work order* with at least one repair, including field pickups — a different unit from a 311 service request. Showing this mismatch is part of what makes the product credible. Never label a request "late" except against a labelled SLA definition.

## 3.4 Data semantics the product must show

- **"Closed" is not "resolved."** Agencies close requests as duplicate, referred, no action needed, or not found. A Data and Semantics page explains status values.
- The dataset covers only requests that can be directed to specific agencies — not all of 311, and not all city problems.
- **A complaint count is not a problem count.** Who files complaints varies by area (socio-spatial reporting bias).
- Field values change over time; all experiments use pinned snapshots.

## 3.5 Scope cut

Store all agencies and problem types. Model the top ~40 problem types (by volume, from DSNY, DOT, DEP, HPD, DPR, NYPD). NYPD noise/parking behave very differently from infrastructure repairs, so NYPD gets its own model segment (decided in Phase 4 from data).

## 3.6 Non-goals

Real dispatch; emergency handling; affiliation with NYC government; claims of causal impact on service time; treating any prediction as an official SLA; exposing granular location or raw text unnecessarily.

---

# 4. Data

## 4.1 Primary dataset

**NYC Open Data — 311 Service Requests from 2020 to Present**

- Dataset page: https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9
- API: https://dev.socrata.com/foundry/data.cityofnewyork.us/erm2-nwe9
- Dataset id: `erm2-nwe9` · SODA endpoint `https://data.cityofnewyork.us/resource/erm2-nwe9.{json,csv}`
- Metadata (column list): `https://data.cityofnewyork.us/api/views/erm2-nwe9.json`
- Updated daily. 2010–2019 data lives in a separate dataset; each is capped at 10 years going forward.
- The publisher states the dataset exposes no requester PII. Location and text still get privacy-aware handling.

## 4.2 Schema (verified 27 November 2026)

API field names (labels in brackets where they differ):

`unique_key`, `created_date`, `closed_date`, `agency`, `agency_name`, `complaint_type` [Problem], `descriptor` [Problem Detail], `descriptor_2` [Additional Details], `location_type`, `incident_zip`, `incident_address`, `street_name`, `cross_street_1`, `cross_street_2`, `intersection_street_1`, `intersection_street_2`, `address_type`, `city`, `landmark`, `facility_type`, `status`, `due_date`, `resolution_description`, `resolution_action_updated_date`, `community_board`, `council_district`, `police_precinct`, `bbl`, `borough`, `x_coordinate_state_plane`, `y_coordinate_state_plane`, `open_data_channel_type`, `park_facility_name`, `park_borough`, `vehicle_type`, `taxi_company_borough`, `taxi_pick_up_location`, `bridge_highway_name`, `bridge_highway_direction`, `road_ramp`, `bridge_highway_segment`, `latitude`, `longitude`, `location`; system field `:updated_at`.

Ingestion compares the live column list with an expected list in `config.py` and **aborts on any missing field**; new fields are logged and reported.

## 4.3 Field eligibility (prediction time = ticket creation)

| Class | Fields |
|---|---|
| Intake-time features | `complaint_type`, `descriptor`, `descriptor_2`, `location_type`, `borough`, `community_board`, `council_district`, `police_precinct`, `incident_zip`, `open_data_channel_type`, derived hour/weekday/month/holiday, coarse location |
| Targets | `agency` (routing); `closed_date - created_date` (duration) |
| Forbidden as features | `closed_date`, `status`, `resolution_description`, `resolution_action_updated_date`, `due_date`, `:updated_at`, `agency`/`agency_name` when agency is the target, any aggregate computed with data after `created_date` |
| Kept out of the product by default | `incident_address`, `bbl`, exact coordinates in UI (aggregate instead), `resolution_description` text |

A test fails the build if any forbidden field enters a feature matrix.

## 4.4 Acquisition strategy

1. **Development sample:** one month (e.g. 2025-01) with selected columns.
2. **Working set:** 2022-01 → latest, all categories, selected columns, one Parquet file per month.
3. **Full backfill (optional):** 2020-01 onward, only if anomaly checks need 2020–2021.

Mechanics:

- Query per month: `$where=created_date >= 'YYYY-MM-01T00:00:00' AND created_date < 'next-month'`, `$order=unique_key`, `$limit=50000`, `$offset` paging, CSV format, selected columns + `:updated_at`.
- Send `X-App-Token` when `SOCRATA_APP_TOKEN` is set.
- Retry with backoff on HTTP 429/5xx; abort after N failures.
- **Resumable:** a month with a manifest is skipped unless `--force`.
- **Reconcile:** compare rows written with the API `count(*)` for the same filter; abort on mismatch.
- **Manifest per file:** query, retrieved_at (UTC), row count, column list, schema hash, SHA-256 of the file.
- **Incremental:** query `:updated_at > watermark AND :updated_at <= run start` (fixed upper bound keeps paging stable), land as a new append-only file under `raw/updates/`. Never watermark on `created_date` — tickets change when they close. Daily loads touch ~600k rows (§1.3), so for weekly refreshes compare this with simply re-pulling the trailing 3 months (`backfill --force`) and keep the cheaper one.
- Raw files are never modified.

## 4.5 Silver layer (normalization)

- Read all raw files (`union_by_name`), keep the latest `:updated_at` per `unique_key` (dedupe).
- Convert missing markers (`""`, `"N/A"`, `"NA"`, `"Unspecified"`, whitespace) to NULL.
- Parse timestamps. Source timestamps are New York local time without zone; store the local value plus a UTC value (`AT TIME ZONE 'America/New_York'`) to handle daylight-saving gaps.
- Normalize agency and borough codes.
- Join the versioned `taxonomy.csv` (problem → 15–20 canonical categories; unmapped → `other`).
- Skip street-name standardization (low value per prior study).
- Add `duration_hours` and `duration_quality`:

| Flag | Rule |
|---|---|
| `open` | `closed_date` is NULL |
| `negative` | `closed_date < created_date` |
| `zero` | `closed_date = created_date` |
| `sentinel` | closed year < 2020 or closed after snapshot time |
| `midnight_bulk` | `closed_date` time is exactly 00:00:00 (bulk-processing signature) |
| `valid` | everything else |

Train duration models only on `valid` rows; report flag rates per agency on a Data Quality page. Also flag `created_midnight` (created exactly at 00:00:00).

## 4.6 Gold layer and features (Phase 5)

Point-in-time correct features at `created_date`: problem, detail, location type, borough, community district, channel, hour, weekday, month, holiday; as-of workload (open requests for same agency × borough at that moment); trailing 7-day volume for same problem × district. Computed with DuckDB window / ASOF joins. A test asserts no feature uses data later than `created_date`.

---

# 5. Architecture

```text
Socrata SODA API ──► ingest.py (monthly backfill, :updated_at incremental, manifests)
                          │
                    data/raw/*.parquet   (immutable, append-only)
                          │
                    silver.py ──► DuckDB: silver_requests (deduped, typed, quality-flagged)
                          │
        ┌─────────────────┼──────────────────┬───────────────┬──────────────┐
   metrics.py        baselines.py       duration.py      anomaly.py      rag.py / assistant.py
   (metric layer)    (routing, median)  (quantile, risk) (dupes, EWMA)   (later phases)
        └─────────────────┴────────┬─────────┴───────────────┴──────────────┘
                                api.py (FastAPI)
                                   │
                    workflow.py ── SQLite: tickets + append-only audit log
                                   │
                         ui/app.py (Streamlit): triage queue, analytics, quality
```

- **Read path** (analytics): DuckDB opened read-only by the API.
- **Write path** (workflow): SQLite only.
- **LLM path**: one function (`llm.py`, Gemini free tier), cached, never touches SQL directly.

---

# 6. Components

## 6.A Routing recommendation (core) and text classification (later)

**Question:** given intake information, which agency (and canonical category) is historically most appropriate?

Routing is nearly a deterministic function of problem type, so a high accuracy alone means little. Evaluate on **confusable boundary cases**:

- Noise: NYPD vs DEP.
- Water leak: DEP vs HPD (inside a building or not).
- Dumping: DSNY vs DEP.
- Street condition / sidewalk: DOT vs DPR.

Core (Phase 4):
1. Majority agency per `complaint_type` (top-k with historical share as confidence).
2. Rule-based map for high-frequency categories.
3. Structured model (LR on one-hot problem/detail/location type/borough) — keep only if it beats (1) on boundary cases.

Later (Phase 7, text):
1. Generate synthetic complaint narratives with **Gemini (free tier, cached)** from `(problem, detail, location type)` in varied styles (terse, angry, misspelled, vague), a few hundred per class. Template generator is the non-LLM mode.
2. Hand-write **150–200 complaints** as the only trusted test set (synthetic-on-synthetic scores are inflated).
3. TF-IDF + logistic regression vs a small fine-tuned transformer; keep one, chosen on the hand-written set. Skip the transformer if TF-IDF meets the target.
4. Report macro-F1, per-class results, boundary-pair confusion, top-k accuracy and calibration (ECE). Below a confidence threshold the ticket goes to **"needs human triage."**

The product states openly that the text classifier is trained on synthetic text.

## 6.B Resolution time and SLA risk

**Prediction time = ticket creation.** Targets:

- **Historical benchmark (core):** P50/P75/P90 of valid durations per segment (problem × agency × borough), trailing 12 months.
- **Quantile regression:** HistGradientBoosting (quantile loss) for P50 and P90 of log-duration.
- **Exceedance classifier (SLA risk):** P(still open after T days), T = segment percentile horizons.
- **Censoring:** train only on tickets old enough that the horizon is fully observed. For open tickets ("likely to remain unresolved?") use a **landmark approach**: at ages 1, 3, 7, 14 days, take tickets still open and predict closure within the next window. Survival models (e.g. `lifelines`) are optional after this works.

State clearly that simple duration regression is conditional on resolved records.

**Evaluation:** temporal split only. Baseline = segment historical median. Metrics: MAE on log-duration, median absolute error, pinball loss, Brier, AUC, calibration, interval coverage (do P90 predictions cover ~90%?). If the model cannot beat the baseline, report that — it is a legitimate finding.

**Drift:** closure times change with policy and staffing. Rolling-window metrics and monthly retraining.

## 6.C Priority recommendation

Tiers, not a learned score:

- **P1:** hazard categories from a reviewed config list.
- **P2:** high predicted SLA risk or a growing cluster.
- **P3:** everything else.

Every recommendation shows its reasons (category, breach probability, cluster size). Evaluated by queue simulation (§6.H), not accuracy.

## 6.D Duplicates, hotspots and anomaly detection

- **Duplicates first:** same normalized location and problem within N days. Duplicates inflate counts and clusters.
- **Concentration:** weekly counts per community district × category; repeated high-volume locations (aggregated).
- **Unusual increases:** seasonal baseline (same week last year / trailing mean) with EWMA flag; STL or negative binomial and CUSUM only if EWMA underperforms. Forecasting uses a seasonal-naive baseline (MAE/WAPE).
- **Spatial clusters (stretch):** project to metres; ST-DBSCAN per category on rolling windows; H3 cells for maps.
- **Validation:** inject synthetic spikes to measure recall at a fixed false-alarm rate; check known events (Aug 2020 volume peak, mid-2020 fireworks noise, Tropical Storm Isaias Aug 2020, Hurricane Ida Sep 2021).
- **Fairness:** report alert rates and model errors per borough; note low-sample groups.

## 6.E Metric layer and operations assistant

**No free-form text-to-SQL.** `metrics.py` exposes parameterized, tested functions with typed, allow-listed arguments and bounded result sizes, e.g.:

- `volume(group_by, start, end, filters)`
- `unresolved_by_area(category, as_of)`
- `agency_resolution_stats(start, end)`
- `category_trend(area, weeks)`
- `benchmark(problem, agency, borough)`
- `quality_report()`
- `likely_to_breach(threshold)` (after Phase 5)

The assistant (Phase 9) only selects a function and its arguments via Gemini (JSON-schema output, validated). No match → it says so instead of guessing. Non-LLM mode: keyword intent router. Read-only DuckDB connection; UI shows the executed query and result. Evaluation: ~50 questions with golden answers.

## 6.F RAG over official policy (Phase 9)

Corpus: Mayor's Management Report agency chapters (DOT, DSNY, DEP, HPD, DPR, NYPD) and NYC 311 service pages.

- Chunk by section; keep page number for citations.
- Local embeddings + keyword search (hybrid); no vector DB.
- Answer only from retrieved text with citations; refuse when nothing is retrieved.
- Treat retrieved text as untrusted evidence, delimited from instructions.
- Evaluate retrieval (hit@k on ~40 hand-made questions, vs keyword-only) separately from answer faithfulness.

## 6.G Ticket workflow and audit (core, Phase 6)

State machine: `New → Suggested → Approved | Rejected → Assigned → In Progress → Resolved | Escalated`.

- The model only produces **suggestions**; a human approves routing.
- Every transition is written to an **append-only audit log**: actor, timestamp, from/to state, model version, confidence, reason.
- Illegal transitions raise errors (tested).
- Rejections with a reason become feedback data for retraining.

## 6.H Replay simulator (Phase 10)

Feed a historical month in time-compressed order as "live" tickets. Per-agency capacity = historical closures per day (config assumption). Compare FIFO vs risk-tiered ordering on severity-weighted SLA breaches. State clearly: this shows policy effects under assumptions, not real-world results.

## 6.I Status summaries (Phase 10)

SQL produces the numbers; the LLM writes prose only. A check verifies every number in the summary appears in the source query result.

---

# 7. Domain model and API

## 7.1 Domain model

- `ServiceRequest`: source key, created/closed timestamps, problem, detail, agency, area, quality flag.
- `Agency`: code, name, documented responsibility.
- `Area`: borough, community district, council district, precinct.
- `RequestSnapshot`: snapshot id, retrieval time, manifest.
- `TriageRecommendation`: proposed agency/category, top-k, confidence, model version, reasons.
- `ResolutionEstimate`: P50/P90, exceedance probability, benchmark, model version.
- `Ticket`: workflow state, assigned agency, priority tier.
- `AuditEvent`: actor, action, from/to state, timestamp, model version, confidence, reason.
- `WorkloadAggregate`: area × category × period counts, snapshot id.
- `Insight`: generated summary linked to query provenance.
- `EvaluationRun`: split dates, metrics, model and snapshot id.

The immutable source snapshot stays separate from cleaned analytical tables.

## 7.2 API surface (FastAPI)

| Method & path | Purpose | Phase |
|---|---|---|
| `GET /health` | Liveness + data presence | 3 |
| `GET /api/v1/data/snapshot` | Snapshot id, row count, date range, manifests | 3 |
| `GET /api/v1/data/quality` | Quality flag rates per agency | 3 |
| `GET /api/v1/analytics/volume` | Volume aggregates (allow-listed group-by) | 3 |
| `GET /api/v1/analytics/areas` | Area-level trends | 3 |
| `GET /api/v1/analytics/benchmark` | Historical P50/P75/P90 for a segment | 3 |
| `POST /api/v1/requests/triage` | Routing recommendation (top-k + confidence) | 4 |
| `POST /api/v1/requests/duration-estimate` | Benchmark + model estimate + SLA risk | 4–5 |
| `GET /api/v1/evaluation/summary` | Metrics, split dates, baseline comparison | 4 |
| `POST/GET/PATCH /api/v1/tickets…` | Workflow transitions + audit | 6 |
| `GET /api/v1/analytics/hotspots` | Aggregated hotspots/anomalies | 8 |
| `POST /api/v1/assistant/query` | Assistant over metric layer | 9 |

Pagination and aggregated outputs only; never return millions of rows. Consistent error schema.

---

# 8. Evaluation and leakage control

## 8.1 Scorecard

| Component | Metric | Baseline to beat |
|---|---|---|
| Ingestion | Row-count reconciliation, schema checks, idempotent re-run | n/a |
| Routing (structured) | Macro-F1, top-k accuracy, boundary-pair confusion | Majority agency per problem |
| Text classifier | Macro-F1, boundary confusion, ECE on hand-written set | TF-IDF + LR |
| Duration | MAE (log), median AE, pinball loss, P90 coverage | Segment historical median |
| SLA risk | Brier, AUC, calibration | Segment historical exceedance rate |
| Anomaly | Recall at fixed false-alarm rate on injected spikes; known events | Simple z-score |
| Forecasting | MAE / WAPE | Seasonal naive |
| Assistant | Accuracy on ~50 golden questions; abstention | n/a |
| RAG | hit@k, faithfulness | Keyword-only search |
| Triage queue | Weighted breaches in simulation | FIFO |
| Fairness | All metrics per borough / category | Report disparities |

Never report accuracy alone for imbalanced classes. Publish real numbers, including failures.

## 8.2 Split design

- Chronological only: **train 2022-01..2023-12, validate 2024, test 2025, monitor 2026.**
- Record exact dates and snapshot id with every result.
- No `unique_key` crosses splits.
- Optional geographic holdout (unseen community districts).
- Fit vectorizers, encoders and imputers on training data only.
- Forecasting uses rolling-origin backtests.

## 8.3 Leakage controls

Prohibited at intake: `closed_date`, resolution text/fields, final status, final agency when agency is the target, later category updates, future-dated aggregates, any post-resolution field. Automated tests reject these columns.

Censoring and selection bias: open tickets are right-censored, not failures and not missing at random. Never drop them silently and then present the model as covering all requests.

Live dataset drift: experiments never rebuild test data from the moving live table; they pin a snapshot.

## 8.4 Checklist before every ML experiment

Answered for every model on 23 December 2026 in [docs/leakage_review.md](docs/leakage_review.md). Repeat for each new model.

- [x] What exact decision does the model support?
- [x] At what timestamp would it run?
- [x] Which fields are known at that timestamp?
- [x] Is the target derived from a later event?
- [x] Does any feature contain a transformed target?
- [x] Are duplicates/linked records separated across splits?
- [x] Is the split chronological?
- [x] Was preprocessing fitted on training data only?
- [x] Is the test set untouched by tuning (model and prompt)?
- [x] Does the benchmark resemble the real operating setting?
- [x] Are drift and label quality documented?

## 8.5 LLM evaluation controls

Fixed, versioned evaluation sets; prompt template version and model version stored with results; retrieval failure separated from generation failure; citation correctness measured separately from fluency; insufficient-evidence questions require abstention; injection documents included in security tests; the model is never the sole judge of its own output; a human reviews a representative subset; evaluation-set changes are versioned and explained.

---

# 9. Security, privacy and responsible use

| Threat | Control |
|---|---|
| Sensitive details in public text | Do not ingest `resolution_description` into features; keep raw text out of UI by default |
| Fine-grained location disclosure | Aggregate maps to district/H3; no exact coordinates or addresses in UI |
| Prompt injection in text | Treat all text as untrusted; it can never change tool permissions |
| Arbitrary SQL | Named metric functions, parameterized SQL, allow-listed group-by columns, read-only DuckDB |
| Incorrect automated routing | Recommendation only; human approval in workflow |
| Model bias across areas | Metrics per borough/category; low-sample groups flagged |
| Misleading SLA claims | Three labelled duration concepts |
| Public data misuse | Follow source terms; no re-identification attempts |
| Secret leakage | `SOCRATA_APP_TOKEN` and `GEMINI_API_KEY` server-side only, read from `.env` (gitignored); `.env.example` dummy values; key never logged or cached |
| Data sent to Gemini free tier | Free-tier content may be used by Google. Sent: public 311-derived aggregates, synthetic prompts, and the assistant question **only when the user picks gemini mode** (the UI warns not to type personal data). Never sent: the hand-written set, complaint text typed into the classifier, secrets |

Application baseline: explicit input schemas, request-size and rate limits, restrictive CORS, safe error messages (no stack traces), pinned and scanned dependencies, HTTPS for any public traffic. LLM baseline: delimit retrieved content, strict structured outputs validated before use, narrow tool schemas, no shell/filesystem/SQL console for the model, tool calls logged with redacted arguments, injection and unauthorized-tool tests.

---

# 10. Testing strategy

| Level | What | Examples |
|---|---|---|
| Unit | Pure logic | Quality flags, taxonomy join, state transitions, benchmark percentiles |
| Data contract | External schema | Expected field list, timestamp parsing, schema-drift abort |
| Integration | Clients + stores | Paging with `httpx.MockTransport`, retry, SQLite audit writes |
| Pipeline | Reproducible ETL | Same raw files → same silver row count and checksum; idempotent re-run |
| ML evaluation | Out-of-sample | Temporal metrics vs baseline, per-class errors |
| Leakage | Feature hygiene | Forbidden columns rejected; no future timestamps in features |
| LLM evaluation | Grounding | Citation support, abstention, JSON validity |
| Security | Adversarial | Injection text, bad group-by column, oversized request |
| API / E2E | Workflows | Triage → approve → assign; analytics endpoints |
| Performance | Limits | Ingest throughput, API latency on full silver table |

**CI (GitHub Actions):** lint (ruff), unit + contract + pipeline + API tests on tiny fixtures, leakage tests. No full data download or large LLM benchmark per commit; full evaluation is a documented command.

---

# 11. Deployment: offline only

Owner decision (27 Nov 2026): the project runs locally only; there is no public hosting (Vercel/GitHub Pages plan dropped). A demo video is recorded after the whole project ends.

- **Local full stack:** Docker Compose (FastAPI + DuckDB file + SQLite; Gemini key passed as a server-side secret), or the venv path in the README.
- The static `demo/` page is viewed locally (`http.server` on 127.0.0.1) and used for the video.

---

# 12. Product and business documentation

Required documents (in `docs/`): problem statement; personas; user journey; PRD with functional and non-functional requirements (latency, reliability, freshness); user stories with acceptance criteria; data dictionary and source/attribution log; **Data and Semantics** page; architecture diagram; API contract (OpenAPI); threat model; model cards and evaluation report; limitations and failure analysis; KPI definitions; setup guide.

Defensible metrics: routing macro-F1 and boundary-pair confusion, duration error vs baseline, P90 coverage, SLA-risk Brier, anomaly recall at fixed false-alarm rate, hotspot stability, dashboard query latency, time to answer a curated operations question, simulated weighted breaches vs FIFO. Never claim reduced city costs or faster real resolution.

---

# 13. Execution plan — from scratch to finish

Core phases (0–6) come first and must each end with a working, tested artifact. Sizes: S ≈ a few days, M ≈ 1 week, L ≈ 2 weeks of part-time work.

## Phase 0 — Setup and profiling (S)

- [x] Probe live schema, row count, date range, free-text availability (done 27 Nov 2026, §1.3).
- [x] Add `.gitignore`, `.env.example`, `pyproject.toml` (pinned), README, CI workflow.
- [x] GitHub repo `Tarankit-Baraik/CityOps`; work lands through pull requests with no Claude attribution (§2.6).
- [x] Create venv and install pinned dependencies.
- [x] `docs/data_semantics.md` (5 Dec 2026): source coverage, complaint vs problem, status values, the three duration labels, quality flags with shares, field eligibility, normalisation, and the definition of every figure.

**Exit:** schema confirmed, environment installs from scratch, semantics doc exists.

## Phase 1 — Ingestion (M) — CORE

- [x] `ingest.py`: monthly backfill (CSV paging, app token, retry), manifest per file, count reconciliation, schema-drift abort, resumable skip.
- [x] Incremental pull on `:updated_at` watermark into `raw/updates/`.
- [x] Tests: paging, reconciliation failure, schema drift, resume, retry, input validation.
- [x] Pull development months (2025-01, 2025-02).
- [x] Pull 2022-01 → 2026-10 (58 complete months, 16,846,374 rows, 529 MB raw Parquet; every month reconciled with the API count). Unauthenticated pulls run ~2.5 min/month per stream; 4–6 parallel month ranges took ~40 min. Transient `RemoteProtocolError`s were absorbed by the retry. November 2026 is partial and left for the incremental pull.

**Exit:** reconciled counts for every month; re-run is idempotent; tests pass.

## Phase 2 — Silver layer and data quality (M) — CORE

- [x] `silver.py`: dedupe on latest `:updated_at`, null normalization, timestamps (local + UTC), quality flags, duration.
- [x] `taxonomy.csv` for the top 60 problem×agency pairs (2022+) → 20 categories.
- [x] Data-quality report (flag rates per agency) via `metrics.quality_report` / `GET /api/v1/data/quality`.
- [x] Tests: each flag rule, dedupe, null markers, DST duration, idempotent rebuild.
- [x] Per-agency midnight rule: an agency with ≥50% of closures at exactly 00:00 records dates only → `date_only` (DOB 88.9% in 2024); elsewhere midnight closures stay `midnight_bulk` (DSNY 4.6%, DEP 0.4%, DOT 0.3%). Both are excluded from hour-level training; DOB durations need a day-level treatment later.
- [x] Taxonomy keyed on (agency, problem), case-insensitive, 141 pairs → 22 categories; unmapped share fell from 4.5% to ~0.25%.

**Exit:** silver row count = distinct keys in raw; quality report published; tests pass.

## Phase 3 — Metric layer and API core (M) — CORE

- [x] `metrics.py`: volume, unresolved-by-area (point-in-time), agency stats, benchmark, quality — parameterized, allow-listed.
- [x] `api.py`: health, snapshot, quality, volume, unresolved, agencies, benchmark.
- [x] GitHub Actions CI (ruff + pytest on fixtures).
- [x] Tests: injection attempts on group-by/filters, bounds, API contracts, missing-DB errors.

**Exit:** analytics answer the four example questions via API; CI green.

## Phase 4 — Baselines and temporal evaluation (M) — CORE

- [x] Routing baseline: majority agency per problem, top-3, macro-F1, top confusions on the temporal test window.
- [x] Duration baseline: segment median with back-off; MAE(log1p), median AE, P90 coverage, per-borough.
- [x] `POST /requests/triage`, `POST /requests/duration-estimate` (benchmark + simulated SLA), `GET /evaluation/summary`.
- [x] Leakage tests (forbidden columns, overlapping windows rejected).
- [x] Run on the real split (train 2022–2023, test 2025) — results in §13.1.
- [x] NYPD segment decided from data (5 Dec 2026, `python evals/run_extra.py duration-agency` → `reports/duration_by_agency.json`): on 2025, NYPD MAE (log1p h) is 0.563 for the pooled model, 0.558 for the segment-median baseline, and 0.565 for an NYPD-only model trained on the same window. A separate segment does not help, so NYPD stays in the pooled model. The pooled model beats the baseline for every other large agency (HPD 0.832 vs 0.876, DSNY 0.772 vs 0.825, DOT 0.917 vs 1.005, DEP 1.033 vs 1.251, DPR 1.491 vs 1.605); for NYPD the baseline is already as good.

**Exit:** baseline metrics recorded in `reports/` with split dates and snapshot id.

## Phase 5 — Duration and SLA-risk models (L) — CORE

- [x] Point-in-time features (`features.py`): 30-day-capped backlog per agency × borough (ASOF join on an event curve), 7-day volume per problem × board, hour/weekday/month; tests prove later rows never change earlier features.
- [x] HistGradientBoosting P50 quantile model on log-duration (`duration.py`).
- [x] SLA-risk classifier: P(duration > segment P90), open tickets older than the SLA labelled as breaches (censoring-aware), younger ones dropped.
- [x] Protocol: fit on train → check on validate → refit on train+validate → test once on 2025; baseline refit the same way; row-paired comparison, Brier/AUC/ECE, per-borough errors.
- Not built (decision): P90 quantile model and landmark models for open tickets. SLA risk already gives the breach probability the product needs; add only if the queue needs "still-open" risk updates.
- Dry-run lesson: an uncapped backlog let never-closed tickets pile up into a calendar-time trend; capping at 30 days fixed the feature, not the drift.

**Exit:** beats baseline on the 2025 test window, or documents that it does not.

## Phase 6 — Workflow, audit and minimal UI (M) — CORE

- [x] `workflow.py`: SQLite tickets + append-only audit (triggers block UPDATE/DELETE), legal-transition table, model version + confidence + risk stored.
- [x] Ticket API: import a historical day as new tickets (routing suggestion uses only history before each ticket's creation), list, get with history, transition (409 on illegal moves).
- [x] Streamlit UI (`ui/app.py`): triage queue sorted by SLA risk, approve/reject/assign/progress, audit log, analytics, data quality, evaluation, 911 notice. Verified in a browser. Replaced by the web frontend (`web/`, served by the API) and removed on 5 Dec 2026.
- [x] Tests: illegal transitions, reason/agency rules, audit immutability, duplicate import, API flow.
- No auth: `actor` is self-declared in the demo. Add auth only if it is hosted for more than one user.

**Exit:** end-to-end ticket flow with human approval works from the UI. **This completes the core product.**

## Phase 7 — Text classifier (M)

- [x] `llm.py`: Gemini Interactions API client (httpx, no SDK), JSON schema output, retry/backoff on 429/5xx, disk cache keyed by (model, API revision, prompt, schema), key never cached or logged. Live calls verified 27 Nov 2026 (`gemini-3.5-flash-lite`): 400 generation calls in 18 min with 429 backoff and no failures.
- [x] `textclf.py`: class list = top 40 problem types in the train window (majority agency, common details, location types); deterministic template generator (non-LLM mode); Gemini generator (validated, cached); TF-IDF word + char n-grams → logistic regression; confidence threshold 0.5 → "needs human triage"; report has hand-written (trusted), cross-generator, and same-source (marked inflated) results.
- [x] `POST /api/v1/requests/classify` + UI form. Text goes only to TF-IDF, is never sent to Gemini, and is not logged.
- [x] `evals/handwritten_complaints.csv` + `evals/README.md` rules.
- [x] Gemini generation (27 Nov 2026): 4,000 rows (40 classes × 10 batches × 10). Cross-generator (train on one generator, test on the other; both synthetic, so neither is a trusted result): template → Gemini macro-F1 0.550, accuracy 0.566, top-3 0.731, agency 0.685, 44% above the 0.5 threshold with 0.827 accuracy there; Gemini → template macro-F1 0.714, accuracy 0.729, top-3 0.856, agency 0.836, ECE 0.298 (under-confident: 36% above threshold, 0.966 accuracy there). Same-source holdouts (0.97–0.98) are inflated. The shipped model trains on template + Gemini.
- [x] Owner wrote 186 hand-written complaints (150 on 3 Dec, 36 more on 4 Dec; 33 of 40 classes; no LLM). Three 4 Dec labels were corrected to the README's own boundary rules the same day, before any tuning (two outdoor leaks `WATER LEAK` → `Water System`, a storm drain `Street Condition` → `Sewer`; dated in `notes`). Trusted result for the shipped template + Gemini model (chosen before scoring): macro-F1 0.414, accuracy 0.511, top-3 0.758, agency 0.613, ECE 0.120; 30.1% of texts clear the 0.5 confidence threshold with 0.768 accuracy. Template text alone: 0.357 / 0.414. Macro-F1 fell from 0.432 with the relabel because `WATER LEAK` now has no true rows, so its one wrong prediction counts as a class scoring 0. Boundary groups (correct / confused inside the group / outside): noise 6/3/2 of 11, water 6/1/5 of 12, dumping 9/1/11 of 21, homeless 5/0/5 of 10, street 18/2/8 of 28, trees/parks 14/0/7 of 21. Most errors leave the group rather than swap sides. Gaps: 7 classes with no rows, including `WATER LEAK` (indoor leaks). A lost header row is now an error, not an empty set.
- Not run (decision, 5 Dec 2026): transformer comparison. No target was agreed before the hand-written set was scored, so a target set now would be chosen after seeing 0.511 accuracy; the 186-row set (33 of 40 classes) is too small to separate two models reliably; and a fine-tuned transformer needs torch, which the project avoids. Revisit when the hand-written set has 300+ rows covering every class.

**Exit:** macro-F1, boundary confusion and ECE on the hand-written set reported.

## Phase 8 — Duplicates, hotspots and anomaly (M)

- [x] Duplicates (`anomaly.py`): same problem type within ~11 m (lat/lon to 4 dp) and 3 days of an earlier request. Caveat: building-level matching also merges different apartments in one building.
- [x] Weekly community board × category series (zero-filled), EWMA (span 8) expectation from earlier weeks only, z with a Poisson floor; trailing 8-week z-score as the baseline.
- [x] Spike injection (one spike per series, threshold set at 1% false alarms on clean weeks) and per-borough alert rates — results in §13.1.
- [x] `GET /api/v1/analytics/hotspots` + UI table.
- Not run (decision): known-event checks (Aug 2020, Isaias, Ida). They need a 2020–2021 backfill, which would change the pinned snapshot and every published number. Spike injection covers detection quality; run these checks with the next full re-snapshot.
- [x] Aggregated map (4 Dec 2026): home-page grid of ~1 km cells (`GET /api/v1/analytics/grid`, cells under 10 requests hidden).
- Dropped: seasonal-naive volume forecast; no user story needs it.

**Exit:** passes spike-injection and known-event checks.

## Phase 9 — Assistant and RAG (L)

- [x] Assistant (`assistant.py`): six allow-listed functions (`volume`, `unresolved_by_area`, `open_past_sla`, `agency_resolution_stats`, `benchmark`, `hotspots`), arguments validated by Pydantic models (`extra="forbid"`, enum values, length/range limits) before anything runs; keyword router (no LLM, default) and Gemini router (JSON schema, question delimited as data). The response shows the function and arguments that ran and the result rows.
- [x] Answers: deterministic template by default; in gemini mode the prose is rejected and the template used if it contains any number not in the result (`llm.unsupported_numbers`).
- [x] Status summary (`summary.py`, moved here from Phase 10): SQL facts (last 7 days vs previous 7 by category, backlog, open past simulated SLA, latest hotspots) → template briefing, or Gemini prose with the same number check. `GET /api/v1/summary`.
- [x] `evals/assistant_golden.jsonl`: 50 questions (40 in scope across all six functions, 10 that must be refused: injection, SQL, personal data, write actions, off-topic). Keyword router: tool 1.00, tool + args 1.00, refusals 1.00 — **in-sample** (the rules and questions were written together), so it proves coverage, not generalisation. Gemini router (27 Nov 2026, `gemini-3.5-flash-lite`, `reports/assistant_eval_gemini.json`): tool 1.00, tool + args 0.80, refusals 1.00. The first run scored 0.175 on args because the schema declared `args` as an empty object, so Gemini always returned `{}`; the schema now lists every argument, and the eval counts args that fail the tool's Pydantic model as wrong. Remaining misses: dropped borough/agency filters on `benchmark` (5), an invented `complaint_type` (2), an extra group-by (1). The prompt was not tuned on these questions. Owner should add held-out questions.
- [x] Injection/safety tests: a model that returns an unknown tool, SQL inside `group_by`, an extra `sql` argument, or a bad area is refused and the tables are untouched; invented numbers are rejected.
- [x] UI Assistant page (mode switch with a Gemini data warning, function/args/result shown, briefing button).
- [x] RAG code (`rag.py`, `POST /api/v1/rag/query`, UI box): `pypdf` 7.2.0 extraction (approved 27 Nov 2026), paragraph chunks that keep doc + page, word + character TF-IDF (handles plurals/inflections), refusal below `MIN_SCORE`, extractive cited answers by default; gemini mode must cite `[n]` excerpts and is rejected if it cites a missing excerpt, cites nothing, or states a number not in the excerpts; excerpts are delimited as data. 10 tests (retrieval, refusal, citation/number checks, injection text, API, hit@k eval).
- [x] Index the real report (27 Nov 2026): the owner downloaded `2026_mmr.pdf` by hand (nyc.gov answers 403 to scripts); `python -m cityops.rag index` → 544 pages, 1,349 chunks. The 2024 and 2025 reports are kept in `data/rag/archive/` and not indexed: with three years indexed, older pages often outranked the 2026 page on the same topic. Gemini answer mode smoke-tested: cited answer accepted on an answerable question; a "not in the excerpts" reply was rejected (no citation) and the extractive answer used.
- [x] Owner wrote 54 retrieval questions (44 answerable, 10 out-of-scope) in `evals/rag_questions.jsonl`. `MIN_SCORE` recalibrated from 0.20 (3-page fixture) to **0.09**: it keeps 29 of the 31 questions whose page TF-IDF retrieves at all; floors up to 0.13 drop right answers (29 → 21) without removing wrong ones. Result (`reports/rag_eval.json`, in-sample for the floor): hit@1 0.409, hit@3 0.591, hit@5 0.659; off-topic refused 5/10. Questions added later are held-out. `python -m cityops.rag pages "phrase" ...` lists the pages that contain every phrase, for writing new questions.
- [x] Hybrid retrieval (owner decision, 27 Nov 2026): TF-IDF missed the right page for 13 of 44 answerable questions (hit@5 ceiling 0.705), mostly informal wording. Added local embeddings: `fastembed` 0.9.1 with `BAAI/bge-small-en-v1.5` (ONNX, 65 MB, cached in `data/models/embed`, no network after the first download; no torch). Score = 0.7 × embedding cosine + 0.3 × TF-IDF cosine, floor 0.50, both chosen on the same 54 questions by right − wrong answers (in-sample). Result (`reports/rag_eval.json`): hit@1 **0.545**, hit@3 **0.705**, hit@5 **0.750** (TF-IDF only: 0.409 / 0.591 / 0.659); off-topic refused **10/10** (was 5/10); wrong answers 17 → 6. Tests use a fake embedder, so CI downloads nothing.
- [x] Held-out evaluation (4 Dec 2026): the owner's 128-question set (LLM-drafted, so every label was checked against the PDF text: 121/128 rows fully on the cited pages; the rest only add computed percentages, kept out of scoring) in `evals/rag_heldout.jsonl`, run once with frozen settings. Retrieval hit@1/3/5 0.716 / 0.879 / 0.897, all pages@5 0.871. Answers scored deterministically (report figures shown, refusals), no LLM judge: extractive excerpts show 51% of the facts, Gemini prose 73% (59% of rows with every fact). Gemini mode may now say "not answerable" or ask which figure, instead of being overridden by the excerpts: it refuses 8 of 12 unanswerable or ambiguous questions (the score floor alone: 1). Known misses: the 3-K narrative-vs-table conflict was not surfaced (only the table chunk was retrieved); 23 Gemini answers were rejected by the checks (13 citation, 8 numbers, 2 both); several number rejections are year shorthand ("FY25" vs "2025"), and 4 refusals had the right page in hand.

**Exit:** evaluation sets pass an agreed threshold (set before running).

## Phase 10 — Priority tiers, simulator, summaries (M)

- [x] Tiers (`priority.py`): P1 = hazard problem type (`config.HAZARD_TYPES`; HEAT/HOT WATER is left out because it is 8.6% of 2025 requests), P2 = SLA breach probability ≥ 0.25 or a hotspot flag in one of the two complete weeks before the ticket, P3 = rest. Every tier carries its reasons.
- [x] Tiers stored on tickets (SQLite schema v2 with a tested v1 → v2 migration), queue ordered by tier then risk, shown with reasons in the UI.
- [x] Replay simulator (`sim.py`): one month of real 2025 tickets per agency queue, hourly slots, capacity = trailing-3-month closures per hour × factor; policies FIFO, tiered, and earliest-deadline-first (a no-ML baseline); results in §13.1.
- [x] Status summaries with a numeric-faithfulness check — done in Phase 9 (the prose needs Gemini).

**Exit:** simulation comparison reported with assumptions stated.

## Phase 11 — Productization (M)

- [x] `Dockerfile` (python:3.12-slim, non-root user, package + web frontend) and `compose.yaml` (api, port bound to 127.0.0.1, `./data` and `./reports` bind-mounted, `.env` optional); pipeline jobs run with `docker compose run --rm api python -m cityops.<step>`.
- [x] Build verified (27 Nov 2026, Docker Desktop, engine 29.9.3): `docker compose build` in 2 min; `docker compose up -d` → `/health` returns `{"status":"ok","database":true}`, the UI loads on :8501 and answers through the api container, and `POST /api/v1/rag/query` returns a cited 2026 MMR page.
- [x] Clean-copy setup test (27 Nov 2026): project copied without `.venv`/`data`, fresh venv (no system packages), `pip install -e ".[dev,ui]"` from the pins in 1 min 54 s, 56/56 tests pass; README pipeline run on one month (347,650 rows): ingest → silver → features → anomaly → API → ticket import with tiers all worked. With a single month the anomaly step has no test-window weeks and reports 0 alerts (expected).
- [x] README leads with data semantics, the three duration labels and results vs baselines; `docs/model_cards.md` covers routing, duration/SLA risk, text classifier, anomaly and tiers.
- Threat model and decisions log stay in this plan (§9, §1.2) rather than being copied into separate files.
- [x] Demo video — owner decision, 23 December 2026: the 1 min 52 s walkthrough in the README covers it.

**Exit:** a new person can run it from the README.

## Phase 12 — Static demo page (local only)

- Owner decisions (27 Nov 2026): a **static page + JSON** instead of Next.js (no build step, no second app to maintain), **built and viewed locally only**; not deployed (offline only).
- [x] `python -m cityops.export_demo` → `demo/data.json` (~99 KB): snapshot, monthly volume by category, data quality, agency stats, borough backlog / past-SLA, latest hotspots, the template briefing and the evaluation reports. Aggregates only; a test fails if request keys, coordinates or ZIP codes appear.
- [x] `demo/index.html`: one static page, no dependencies. Demo-mode and 911 notice with the snapshot id and dates; stat tiles; monthly line chart (top 4 categories, palette validated light + dark, legend, end labels when they fit, crosshair tooltip, arrow-key reading, table view); results vs baselines; queue replay with its assumptions; briefing; backlog; hotspots; data quality. Light and dark themes.
- [x] Data re-exported on 5 Dec 2026 with the current evaluation reports.
- [x] Checked in the browser pane: desktop (dark and light) and 375 px phone width (chart resizes to keep 12 px text, tables scroll inside their box, no page-level horizontal scroll, no console errors).
- Deploy: dropped (owner decision, 27 Nov 2026: offline only).

**Cut rule:** if time runs short, cut from the end (12 → 9), never thin the core (0–6).

---

## 13.1 Measured results (snapshot `3b62c4555c3e`, 27 Nov 2026)

Routing, duration, SLA risk, hotspots and the replay were scored again on 24 Dec 2026, after each problem name got one spelling.

Data: 16,846,374 requests created 2022-01-01 → 2026-10-31. Split: train 2022–2023, validate 2024, test 2025. Duration models are refit on 2022–2024 before the single 2025 test, with the baseline refit the same way; they use a deterministic 1M-row hash sample per window. Reports: `reports/*.json`.

| Component | Metric (2025 test) | Model | Baseline | Note |
|---|---|---|---|---|
| Routing (majority agency per problem and detail) | Accuracy / macro-F1 / top-3 (n = 3,655,759) | 0.9951 / 0.9215 / 0.9991 | — | It *is* the baseline. Largest confusion: Encampment true DHS → predicted NYPD (14,278). |
| Duration P50 | MAE on log1p(hours) | **0.7480** | 0.7839 | −4.6%; validate 0.7404 vs 0.7906 |
| Duration P50 | Median abs. error (hours) | **4.22** | 4.54 | valid closed requests only; 1.5% of 2025 still open and excluded |
| Segment P90 benchmark | P90 coverage (target 0.90) | — | 0.869 | Under-covers: 2025 closures are slower than 2022–23 (drift) |
| SLA risk (P > segment P90) | Brier / AUC / ECE (n = 947,456, 12.4% positive) | **0.1072 / 0.706 / 0.024** | 0.1092 / 0.482 / 0.025 | Baseline rate is ~constant by construction, so its AUC ≈ 0.5 |
| Anomaly (EWMA) | Recall at 1% false alarms, spike = k·√expected | k=4: **0.217**, k=8: **0.752**, k=16: 0.929 | z-score: 0.176 / 0.687 / 0.929 | 1,530 injected spikes; 1,315 alerts since 2025-01 |
| Duplicates | Share of requests | 32.6% | — | heat/hot water 57%, noise 48%, parking 31%, street 8% |
| Text classifier | 186 hand-written complaints: macro-F1 / accuracy / top-3 / agency / ECE | **0.414 / 0.511 / 0.758 / 0.613 / 0.120** (template + Gemini) | template only 0.357 / 0.414 / 0.661 / 0.554 / 0.047 | Shipped model fixed before the set was scored. 30.1% clear the 0.5 threshold, 0.768 accurate there. Three labels corrected to the README rules on 4 Dec |
| Assistant router (keyword) | 50 golden questions: tool / tool+args / correct refusals | 1.00 / 1.00 / 1.00 | — | In-sample: rules and questions written together |
| Assistant router (Gemini) | same 50 questions | 1.00 / 0.80 / 1.00 | keyword 1.00 / 1.00 / 1.00 | Prompt not tuned on these questions; misses are dropped filters |
| RAG retrieval (2026 MMR) | hit@1 / @3 / @5 (44 answerable) · off-topic refused | **0.545 / 0.705 / 0.750 · 10/10** (hybrid) | 0.409 / 0.591 / 0.659 · 5/10 (TF-IDF only) | Weight 0.7 and floor 0.50 set on these questions (in-sample) |
| RAG held-out (128, LLM-drafted, verified) | hit@1/3/5 · all pages@5 · facts shown extractive / Gemini · unanswerable refused (floor / Gemini) | **0.716 / 0.879 / 0.897 · 0.871 · 0.511 / 0.725 · 1/12 / 8/12** | — | Never tuned on. Easier than the owner set (crisp single-fact wording). Gemini: 23 answers rejected by the checks, 4 refusals with the page in hand |

Replay simulation, March 2025 (281,284 tickets; tiers P1 6.3%, P2 13.1%, P3 80.6%; hazard list as reviewed 28 Nov 2026, matched without regard to case since 23 Dec 2026). Breach rate / severity-weighted breaches per 1,000 / P1 · P2 · P3 breach rates / median wait:

| Capacity | FIFO | Tiered | Earliest deadline first (no ML) |
|---|---|---|---|
| ×1.00 (trailing-3-month closure rate) | 21.0% / 222 / 8.9 · 35.1 · 19.7% / 4.3 h | 18.8% / 188 / **0** · **4.1** · 22.7% / 3.0 h | **17.7% / 177** / 0 · 30.6 · 17.0% / 1.0 h |
| ×0.95 (5% short) | 38.6% / 402 / 12.5 · 57.2 · 37.6% / 13.8 h | **31.8% / 318** / **0** · **4.2** · 38.8% / 9.5 h | 36.8% / 368 / 0 · 57.9 · 36.2% / 7.8 h |

Reading: at nominal capacity a simple deadline rule beats the tiered policy on total breaches; when capacity is 5% short, tiered wins clearly and is the only policy that keeps P2 (high-risk) breaches low. Tiered pays for this with slightly more P3 breaches. These are simulation results under the stated assumptions (queue wait only, constant capacity, simulated SLAs), not real-world outcomes.

Error by borough (model, 2025): P50 MAE Brooklyn 0.686, Queens 0.734, Manhattan 0.729, Staten Island 0.774, Bronx 0.851 (worst). SLA-risk Brier: Queens 0.098 … Staten Island 0.140 (worst). Alert rates per borough: 0.72–0.93% of series-weeks.

Data quality by agency (all rows): NYPD 100% `valid`; HPD 98.3%; DSNY 93.4% (5.9% `midnight_bulk`); DOT 87.6% (8.0% `zero`, 1.3% `negative`); DPR 85.4% (14.6% `open`); DOB 0% `valid` (87.7% `date_only`); DOHMH 64.8% (29.4% `zero`).

What this means: routing from the problem type is already near-perfect except for genuinely shared problems (Encampment), so the text classifier only matters where the problem type is unknown. The duration model's gain over the segment median is real but small. The SLA-risk model gives the queue an ordering signal (AUC 0.71) that the baseline does not have. Hotspot detection reliably catches large spikes (k ≥ 8) but not small ones in overdispersed series.

# 14. Risks

| Risk | Mitigation |
|---|---|
| Synthetic-text leakage / inflated scores | Hand-written test set is the only trusted test |
| Label shift from policy changes | Temporal splits, rolling metrics, monthly retraining |
| Live data drift breaks reproducibility | Pinned snapshot ids and manifests |
| Gemini free-tier quota, outage or model retirement | Disk cache, 429 backoff, model ID in `GEMINI_MODEL`, non-LLM mode is first-class, CI never calls the API |
| Socrata throttling or outages | App token, backoff, resumable monthly files |
| Scope creep (RAG, simulator, assistant) | Core-first order; cut from the end |
| Licensing and affiliation claims | NYC Open Data terms; disclaimer in UI and README |
| Disk/memory on laptop | Selected columns, Parquet, DuckDB; no pandas full loads |

---

# 15. Portfolio positioning

**Interview narrative:** "I can work with large public operational datasets, avoid leakage, build measurable baselines, and turn model outputs into a useful, human-approved operations workflow."

Lead the README with data-semantics work, the three-way SLA distinction and baseline comparisons — these show judgement a dashboard cannot.

Enterprise analogies: triage/assignment in ServiceNow and Jira Service Management; case routing in Salesforce Service Cloud; spatio-temporal demand patterns (ride-hailing/logistics roles).

**Keywords (only if implemented):** Large-Scale Data Engineering, NYC Open Data, Socrata API, DuckDB, Parquet, Geospatial Analytics, Spatio-Temporal Analysis, Text Classification, Resolution-Time Modelling, Quantile Regression, Censoring/Survival Analysis, Time-Series Backtesting, Model Evaluation, FastAPI, RAG, Human-in-the-Loop, Audit Logging.

**Résumé bullet template:**

> Built a civic-operations decision-support platform over [N] NYC 311 service requests ([date range], snapshot [id]); engineered leakage-controlled intake features for [routing/duration], achieved [metric] vs [baseline] on a chronological 2025 holdout, and exposed SLA-risk and workload analytics through a FastAPI service with a human-approved triage workflow.

Replace every bracket with a measured value from the pinned snapshot. Do not copy the live headline row count if only a sample was processed.

---

# 16. Sources

- NYC Open Data — 311 Service Requests from 2020 to Present: https://data.cityofnewyork.us/Social-Services/311-Service-Requests-from-2020-to-Present/erm2-nwe9
- Data.gov catalogue: https://catalog.data.gov/dataset/311-service-requests-from-2010-to-present
- Socrata API docs for the dataset: https://dev.socrata.com/foundry/data.cityofnewyork.us/erm2-nwe9
- NYC Open Data — 311 dataset updates and schema changes: https://www.nyc.gov/opendata/news/all-news/311-Service-Requests-Updates
- Mayor's Management Report (agency chapters): https://www.nyc.gov/site/operations/performance/mmr.page
- GitHub Actions limits: https://docs.github.com/en/actions/reference/limits

Dataset facts in §1.3 were measured on 27 November 2026. NYC 311 is a live dataset; re-measure from the pinned snapshot before publishing any number.
