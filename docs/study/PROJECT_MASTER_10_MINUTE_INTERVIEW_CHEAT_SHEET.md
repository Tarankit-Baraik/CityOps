# CityOps AI — 10-Minute Pre-Interview Cheat Sheet

Standalone revision sheet. Every number is from `reports/*.json` (snapshot `3b62c4555c3e`) or a run on 7 Dec 2026. Full explanations: `MASTER_PROJECT_DEEP_DIVE_AND_INTERVIEW_BIBLE.md`.

---

## 11.1 One-sentence hook

"CityOps is a local decision-support system over 16.8 million NYC 311 requests that suggests the agency, estimates duration and deadline-breach risk, ranks tickets by priority with reasons, and lets a human approve every decision through an audited workflow."

## 11.2 60-second pitch

"311 teams handle ~290,000 requests a month, but the public data misleads: 'closed' isn't 'resolved', a third of complaints are near-duplicates, some agencies log only dates, and open tickets have unknown durations. I built a Python pipeline that ingests 58 months from the Socrata API with count reconciliation, cleans it in DuckDB with a quality flag per row, and builds point-in-time features. A gradient-boosting model predicts median duration and the probability of breaching a simulated deadline, evaluated on a 2025 holdout against baselines: AUC 0.71 versus 0.48. A FastAPI service and web UI give dispatchers a triage queue where each suggestion needs approval and every move goes to an append-only audit log. In a replay of March 2025 with 5% less capacity, tiered ordering cut breaches from 38.6% to 31.8%. Optional Gemini features can't invent numbers or run SQL."

## 11.3 Architecture in five arrows

`Socrata API → ingest (Parquet + manifests) → silver/features in DuckDB → models + metrics + anomalies → FastAPI (+ SQLite tickets/audit) → browser UI`

## 11.4 Tech-stack "why" table

| Tool | Role | What it does | Why used | Alternative |
|---|---|---|---|---|
| Python 3.12 | Language | Everything backend | Data/ML/API ecosystem | — |
| httpx | HTTP client | Socrata + Gemini calls, retries | Mockable transport for tests | requests, SDK |
| PyArrow / Parquet (zstd) | Raw storage | CSV pages → immutable files | Columnar, compressed, replayable | CSV |
| DuckDB 2.0.1 | Analytics DB | Silver, features, all metrics | Embedded columnar OLAP, no server | PostgreSQL, pandas |
| SQLite | Workflow DB | Tickets + append-only audit | Transactions, triggers, zero ops | PostgreSQL |
| scikit-learn 1.8 | ML | HGB quantile + classifier; TF-IDF + LR | Installed, quantile loss, native categoricals | LightGBM |
| pandas / NumPy | Data frames | Training frames, EWMA, simulator | Standard | Polars |
| FastAPI + Pydantic + Uvicorn | API | Routes, validation, DI, docs | Validation from type hints | Flask |
| fastembed (bge-small, ONNX) | Embeddings | Dense retrieval | Local, no torch, offline after download | sentence-transformers |
| pypdf | PDF | Page text for RAG | Keeps page numbers | PyMuPDF |
| Gemini free tier (REST) | Optional LLM | Router, prose, synthetic text | Zero cost; every feature has a non-LLM mode | Local LLM, paid API |
| Vanilla JS + MapLibre | UI | 6 pages + map | No build step; served by the API | React |
| pytest / ruff / GitHub Actions | Quality | 103 tests, lint, CI | Offline tests on fixtures | — |
| Docker / Compose | Packaging | Non-root image, 127.0.0.1 port | Reproducible local stack | — |

## 11.5 Top five engineering decisions

| Decision | Why | Alternative | Main trade-off |
|---|---|---|---|
| DuckDB for analytics, SQLite for tickets | Opposite workloads (OLAP vs OLTP) | One PostgreSQL | No cross-store transaction; single writer per file |
| Metric layer, no text-to-SQL | Safety, consistent numbers, testable | LLM writes SQL | Assistant covers only 6 question shapes |
| Chronological split (train 22–23, val 24, test 25), no 2020–21 | Honest future evaluation; COVID regime | Random split | Less data; drift shows up |
| Flag data quality (7 flags) instead of deleting | Keep counts, expose problems | Drop bad rows | Every duration query must filter `valid` |
| Human-approved state machine + append-only audit | No autonomous consequential actions | Auto-routing | Audit `actor` self-declared (no auth) |

## 11.6 Numbers to memorise

| Number | Meaning |
|---|---|
| **16,846,374** requests, 2022-01-01 → 2026-10-31, 58 months, snapshot **3b62c4555c3e** | The data |
| Routing **0.9951** accuracy, macro-F1 0.9215 (n = 3.66M) | Majority agency per type and detail ≈ lookup; errors on shared types (Encampment DHS→NYPD) |
| Duration P50 MAE log1p **0.7480 vs 0.7839** (−4.6%); median AE **4.22 h vs 4.54 h** | Small real gain |
| SLA risk AUC **0.706 vs 0.482**; Brier **0.1072 vs 0.1092**; ECE 0.024 | Risk model ranks; baseline ≈ constant by construction |
| Breach base rate **12.4%** (2025); `P2_RISK` **0.25** | Threshold ≈ 2× base rate |
| P90 coverage **0.869** (target 0.90) | Drift: 2025 closures slower |
| Duplicates **32.6%** | Same type, ~11 m, 3 days |
| Hotspot recall at 1% FAR, k = 4/8/16: **0.22 / 0.75 / 0.93** vs 0.18 / 0.69 / 0.93 | Large spikes caught |
| Sim March 2025: 281,284 tickets; P1 6.3%, P2 13.1%, P3 80.6% | Tier mix |
| Breaches ×1.0: FIFO 21.0%, tiered 18.8%, **deadline 17.7%** | Deadline-first best at nominal |
| Breaches ×0.95: FIFO 38.6%, **tiered 31.8%**, deadline 36.8% | Tiered best when short |
| Text classifier (186 hand-written): **0.51 acc**, macro-F1 0.41, top-3 0.76, agency 0.61 | Real score; 0.98 synthetic is inflated |
| 30.1% texts above 0.5 confidence, 76.8% accurate there | Rest → human triage |
| Assistant keyword tool+args: 1.00 (50, in-sample), **0.81** (32 held-out); Gemini 0.85 / 0.77 | Generalisation |
| RAG calibration hit@5 0.75, off-topic refused 10/10 (tuned) | In-sample |
| RAG held-out (170): hit@1/3/5 **0.73 / 0.90 / 0.91**; facts shown extractive 0.57 vs Gemini **0.72** | Held-out |
| 103 tests passed; ruff clean | Verification |
| Import 25 tickets: ~50 s → **8.5 s** after batching | Measured fix |

## 11.7 Top three technical challenges

| Challenge | Root cause | Resolution | What I learned | Source |
|---|---|---|---|---|
| DOB 0% valid durations | One global midnight rule; DOB records dates only (~89%) | Per-agency rule: ≥50% midnight → `date_only` | Data-quality rules must match each source | Documented (plan §1.3, Phase 2) |
| Gemini router args 0.175 | JSON schema had `args` without properties → Gemini returned `{}` | List every arg with enums; score invalid args as wrong | Evaluate arguments, not just tool choice | Documented (commit 698635a) |
| "database is locked" (8/300 calls) | Schema script ran (a write) on every open | Schema only on new/migrated files + WAL | Idempotent DDL still locks | Documented (commit 9a9e9ca) |

(Also documented: uncapped backlog trend → 30-day cap; RAG TF-IDF missed 13/44 → hybrid; stale double-click moves → compare-and-set; import 50 s → 8.5 s by batching.)

## 11.8 Top three limitations

| Limitation | Why it matters | How I'd fix it |
|---|---|---|
| No authentication; `actor` self-typed | Audit "who" untrustworthy; unsafe if shared | Auth + roles; actor from identity |
| Models score only historical requests in the `features` table | Can't score a brand-new ticket | Online feature function with parity tests |
| Evidence is offline only (simulated SLAs, simulation assumptions) | No proof of real-world benefit | Shadow pilot; acceptance and breach metrics |

Also know: text classifier 0.51; I found and fixed old `ops.sqlite` files not switching to WAL; RAG floor can't refuse on-topic unanswerable questions (1/17).

## 11.9 Files and functions to explain immediately

| File | Function / object | One-line purpose |
|---|---|---|
| `config.py` | `FORBIDDEN_FEATURES`, `SPLITS`, `HAZARD_TYPES`, `P2_RISK` | Contracts and thresholds |
| `ingest.py` | `fetch_month`, `_get`, `_write` | Reconciled, retried, atomic ingestion |
| `silver.py` | `SILVER_SQL` | Dedupe, UTC, NULLs, 7 quality flags, category |
| `features.py` | `FEATURES_SQL` | Backlog via event curve + ASOF join; 7-day volume |
| `metrics.py` | `volume`, `route`, `benchmark` | Allow-listed SQL; routing baseline; back-off |
| `duration.py` | `ROWS_SQL`, `train`, `score` | Censoring labels; HGB P50 + risk; batched scoring |
| `workflow.py` | `TRANSITIONS`, `transition` | State machine; compare-and-set; audit triggers |
| `priority.py` | `tier` | P1/P2/P3 rule with reasons |
| `sim.py` | `simulate` | Heap queue replay |
| `llm.py` | `generate_json`, `unsupported_numbers` | Cached Gemini; number guard |
| `assistant.py` | `TOOLS`, `answer` | 6 allow-listed tools; validate before execute |
| `rag.py` | `score_chunks`, `retrieve`, `answer` | 0.7 dense + 0.3 TF-IDF; 0.50 floor; checked prose |
| `api.py` | `db`, `_create`, `tickets_import` | DI, point-in-time ticket creation |

## 11.10 Top 30 likely questions — ready answers

1. **What is it?** Decision support for NYC 311: routing, duration, breach risk, priority, human-approved workflow, analytics, assistant, report search.
2. **Data?** 16.8M public requests, 2022–2026, Socrata `erm2-nwe9`, pinned snapshot.
3. **Users?** Dispatchers, supervisors, analysts.
4. **Architecture?** Batch pipeline → DuckDB; FastAPI reads read-only; tickets in SQLite; vanilla-JS UI; optional Gemini.
5. **Why DuckDB?** Embedded columnar analytics on one machine; no server.
6. **Why SQLite too?** Transactions and triggers for tickets; DuckDB is single-writer analytics.
7. **How do you ensure complete ingestion?** Schema check, count reconciliation, column check, duplicate-key check, atomic write, manifest last.
8. **Dedupe?** Keep latest `:updated_at` per `unique_key` with `QUALIFY row_number()`.
9. **Why UTC?** DST makes local differences wrong by an hour.
10. **Quality flags?** open, negative, zero, sentinel, date_only, midnight_bulk, valid; only valid trains.
11. **Leakage?** Prediction at creation; forbidden fields; strictly-earlier features; chronological split; tests.
12. **Split?** Train 2022–23, validate 2024, test 2025; 2020–21 excluded (COVID).
13. **Routing model?** Majority agency by type and detail (type alone when the detail has < 30 earlier requests), 12-month window; < 0.8 share → human triage.
14. **Duration model?** HGB quantile 0.5 on log1p hours; valid closed rows; 1M hash sample.
15. **Risk model?** HGB classifier for P(duration > segment P90); open past SLA = breach; younger open dropped.
16. **Why baseline AUC ≈ 0.5?** SLA = each segment's P90 → ~10% breach everywhere → constant prediction.
17. **Results?** MAE 0.75 vs 0.78; AUC 0.71 vs 0.48; Brier 0.107 vs 0.109.
18. **Priority?** P1 hazard type; P2 risk ≥ 0.25 or recent hotspot; else P3; reasons stored.
19. **Simulator?** Hourly capacity per agency, heap queue; tiered best when capacity short, deadline-first at nominal.
20. **Anomalies?** De-dup weekly counts per board × category; EWMA z with √mean floor; spike-injection eval.
21. **Workflow?** New→Suggested→Approved/Rejected→Assigned→In Progress→Resolved/Escalated; reasons required; append-only audit.
22. **Double-click?** `WHERE id=? AND state=?` → second move gets 409.
23. **Assistant?** Picks one of 6 metric functions; Pydantic `extra="forbid"`; keyword default, Gemini optional.
24. **SQL injection?** Values parameterised; identifiers allow-listed; read-only DuckDB.
25. **LLM hallucination?** Number check vs source data; template/extractive fallback; citations required in RAG.
26. **RAG?** MMR PDF, 1,349 chunks, hybrid 0.7/0.3, floor 0.50, top-3 cited; held-out hit@5 0.91.
27. **Text classifier?** Synthetic training text; TF-IDF word+char + LR; 0.51 on hand-written; < 0.5 → human.
28. **Testing?** 103 offline tests: contracts, flags, leakage, workflow, API, guardrails; CI on every PR.
29. **Deployment?** Local only; Docker non-root bound to 127.0.0.1.
30. **Next steps?** Auth, online scoring, precomputed segment stats, rolling backtests with CIs.

## 11.11 Difficult questions — short defensible answers

1. **"Routing is 99.5% — so why ML?"** It isn't ML; it's a baseline lookup. Value is flagging shared types for humans.
2. **"4.6% better — worth it?"** For P50 alone, barely; the same features give the risk model real ranking (AUC 0.71). Per-agency gains are larger (DEP, DOT).
3. **"51% accuracy is useless."** Top-3 is 76%; only confident predictions (30%, 77% accurate) are suggested; the rest go to humans; measured on person-written text, not inflated synthetic text.
4. **"Isn't your SLA made up?"** Yes — labelled "Simulated SLA (assumption)"; no comparable official targets exist; `published_target` is always null.
5. **"Doesn't the simulation prove it works?"** No — queue wait only, constant capacity, simulated SLAs; it compares policies under stated assumptions.
6. **"Your RAG parameters were tuned on the test set?"** On the 54-question calibration set (labelled in-sample); the 170-question held-out set was never tuned on.
7. **"Held-out RAG questions were LLM-written."** Yes, documented; labels checked against the PDF; they're easier, so I report both sets.
8. **"Keyword router 1.00 is cheating."** In-sample by design (rules and first 50 questions written together); the 32 added questions give 0.81.
9. **"What stops the LLM running SQL?"** It can only name one of six functions; args validated; tests feed malicious routes.
10. **"Can the number check be fooled?"** Yes — swapped numbers pass; it checks presence, not attribution.
11. **"Who can tamper with the audit log?"** Not via SQL UPDATE/DELETE (triggers), but anyone with file access; and the actor is self-declared.
12. **"Is it real-time?"** No; scores requests already in the batch `features` table.
13. **"Load capacity?"** Not measured; never load-tested.
14. **"Test coverage?"** Not measured (no coverage tool); 103 tests across all modules except the JS frontend.
15. **"Why no transformer?"** Documented decision: no pre-set target, 186 rows too few to separate models, avoids torch.
16. **"Did you write everything yourself?"** Answer precisely: your decisions, your code, AI-assisted parts, what you verified.

## 11.12 Rapid-fire triggers

- **API:** contract between programs; here HTTP + JSON via FastAPI.
- **422 / 409 / 503:** invalid input / conflicts with state / dependency unavailable.
- **Dependency injection:** framework supplies resources (`Depends(db)`), cleans up after `yield`.
- **OLAP vs OLTP:** big scans vs small safe updates; DuckDB vs SQLite.
- **Parquet:** columnar compressed file format.
- **Idempotent:** re-run gives the same result.
- **Watermark:** "loaded up to here" = max `:updated_at`.
- **Schema drift:** upstream columns change → abort.
- **Window function:** row-wise calc over related rows (`OVER`).
- **ASOF join:** match to latest earlier row.
- **Leakage:** using information unavailable at prediction time.
- **Censoring:** outcome not yet observed (open tickets).
- **Quantile loss:** penalty that makes a model predict a percentile.
- **log1p:** log(1 + x), tames long tails.
- **AUC:** probability a positive ranks above a negative.
- **Brier:** mean squared probability error.
- **ECE:** predicted vs observed rate gap.
- **Macro-F1:** F1 averaged equally across classes.
- **EWMA:** exponentially weighted average; recent weeks matter more.
- **FAR:** false-alarm rate; fixed at 1%.
- **TF-IDF:** term weight = frequency × rarity.
- **Embedding:** meaning as a vector; compare with cosine.
- **RAG:** retrieve evidence, then answer from it with citations.
- **Prompt injection:** text trying to override instructions; treat as data, restrict actions.
- **State machine:** allowed transitions only.
- **Optimistic concurrency:** update only if unchanged since read.
- **WAL:** SQLite write-ahead log; readers don't wait for writer.
- **Authentication / authorisation:** who you are / what you may do — neither implemented.

## 11.13 What I must never claim

- That it is deployed, in production, hosted, or used by NYC.
- That it reduced resolution times, saved money, or improved city service.
- That SLAs are official targets, or that "late" means late against policy.
- That simulation results are real-world outcomes.
- That routing accuracy (99.5%) is a model achievement.
- That the text classifier is ~98% accurate (that is the inflated synthetic score).
- That the assistant is 100% accurate (in-sample on the first 50 questions only).
- That RAG parameters were chosen on held-out data.
- That it handles real-time requests or brand-new tickets.
- That it has authentication, user accounts, role-based access, or rate limiting.
- Any latency, throughput, memory or test-coverage number (none measured).
- That LightGBM, transformers, survival models, landmark models, or a P90 quantile model were tried (they were not).
- That known historical events (2020 surge, Isaias, Ida) were detected (not checked).
- That anomaly alerts are confirmed real problems.
- That a vector database, LangChain, message queue or cloud service is used.
- That the LLM guard eliminates hallucinations.
- Sole authorship of parts written by an AI assistant or LLM-written evaluation sets.

## 11.14 Final interview scripts

**30-second pitch.** "I built CityOps, a local decision-support system over 16.8 million NYC 311 requests. It cleans the public data, predicts typical duration and deadline-breach risk with models evaluated on a 2025 holdout, ranks tickets with explained priority tiers, and gives dispatchers a triage queue where every suggestion needs human approval and is recorded in an append-only audit log."

**60-second pitch.** See §11.2.

**2-minute walkthrough.** "Data: I pull 58 months from Socrata in 50k-row CSV pages, reconcile counts, and write immutable Parquet with manifests; a snapshot id hashes those files. Silver in DuckDB keeps the latest version of each request, converts timestamps to UTC, and assigns one of seven duration-quality flags — DOB, for example, only records closure dates. Features are point-in-time: backlog from an event curve with an ASOF join, 7-day volume with a window ending just before the ticket. Models: routing is a majority lookup at 99.5% because problem type and detail nearly determine the agency, so I flag shared types for humans instead. A HistGradientBoosting quantile model predicts median hours (MAE 0.75 vs 0.78), and a classifier predicts breaching a simulated SLA — the segment P90 — with censoring-aware labels: AUC 0.71 vs 0.48. Priority is a rule — hazard, high risk or recent hotspot — evaluated in a queue replay where tiered ordering cut breaches from 38.6% to 31.8% at 5% less capacity, though deadline-first wins at full capacity. Serving: FastAPI with read-only DuckDB, a SQLite state machine with append-only audit triggers and compare-and-set transitions, and a vanilla-JS UI. The LLM is optional and fenced: it can only choose one of six analytics functions, and any prose with numbers not in the data is rejected. 103 offline tests run in CI."

**Biggest challenge.** "Timestamp quality. A single midnight rule made DOB 0% valid because DOB records dates without times for ~89% of closures. I made the rule per agency: majority-midnight agencies get `date_only`; others get `midnight_bulk`. Both are excluded from hour-level models but stay in counts and on a data-quality page."

**Biggest technical decision.** "Not letting the LLM write SQL. A metric layer of six tested, allow-listed functions means the model only picks a function and validated arguments. It limits what the assistant can answer, but it removes injection risk and keeps numbers consistent."

**Biggest limitation.** "No authentication, so the audit log's actor is self-declared; and the models only score requests already in the batch feature table. Both are fine for an offline prototype and are the first things I'd fix before any shared use."

**Future improvement.** "Online scoring for new requests with parity tests against the batch features; precomputed segment statistics to remove a ~2-second per-call cost; rolling backtests with bootstrap confidence intervals; and auth with roles."
