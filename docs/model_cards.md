# Model cards

All models run on NYC 311 data snapshot `3b62c4555c3e` (16,846,374 requests created 2022-01-01 → 2026-10-31,
pulled 27 Nov 2026). Split: train 2022–2023, validate 2024, test 2025. Prediction time is always ticket
creation; post-intake fields (`closed_date`, `status`, resolution fields, `:updated_at`) are banned from features
and a test enforces it. Full numbers: `reports/*.json` and plan §13.1.

## routing-majority-v2 (agency suggestion)

- **Does:** suggests an agency from the problem type and its detail: historical agency shares in the 12 months before
  the ticket. A detail with fewer than 30 earlier requests falls back to the whole problem type.
- **Input:** `complaint_type` and `descriptor`.
- **Result (2025):** accuracy 0.9951, macro-F1 0.921, top-3 0.9991 on 3,655,759 requests.
- **Changed in v2 (24 Dec 2026):** each problem name has one spelling. In v1, capital letters gave away the agency for
  elevator and plumbing requests, which HPD and DOB share; v2 separates them by the detail.
- **Fails on:** problem types that two agencies share. The largest error is Encampment: DHS tickets predicted as NYPD (14,278).
  Below a 0.8 share the ticket is marked "needs human triage".
- **Use:** a suggestion only; a dispatcher approves or rejects it, and the audit log records that decision.

## duration-hgb-v1 (typical duration and SLA risk)

- **Does:** (1) P50 of resolution hours (HistGradientBoosting, quantile loss, on log1p hours); (2) probability that the
  request exceeds its simulated SLA (segment P90 from the training window).
- **Inputs:** problem type, detail, location type, agency, borough, community board, channel, hour, weekday, month,
  30-day-capped backlog for the agency and borough, and 7-day volume for the problem type and community board. Backlog and volume use only earlier events.
- **Training:** fit on 2022–2023, checked on 2024, refit on 2022–2024, tested once on 2025 (1M-row deterministic
  hash sample per window). The baseline is refit the same way.
- **Result (2025):** P50 MAE (log1p h) 0.748 vs baseline 0.784; median abs. error 4.22 h vs 4.54 h.
  SLA risk Brier 0.1072 vs 0.1092, AUC 0.706 vs 0.483, ECE 0.024.
- **Censoring:** duration targets use valid closed requests only. For SLA risk, a ticket still open after its SLA
  counts as a breach; open tickets younger than their SLA are dropped.
- **Label timing:** 1.8% of training closures happened after the training cutoff. Without them the model still beats its
  baseline by about the same margin (Brier 0.1087 vs 0.1120); see [leakage review](leakage_review.md).
- **Not covered:** DOB (closure dates have no time, flagged `date_only`), `zero`/`negative`/`midnight_bulk` rows.
- **Disparities:** P50 error is highest in the Bronx (0.851) and lowest in Brooklyn (0.686); SLA-risk Brier is worst
  in Staten Island (0.140).
- **Drift:** the segment P90 covered only 86.9% of 2025 closures (target 90%); closures got slower. In the first
  half of 2026 breach-risk AUC fell to 0.669. Retrain monthly.
- **Per agency (2025, `reports/duration_by_agency.json`):** the model beats the baseline for HPD, DSNY, DOT, DEP, DPR,
  DOHMH and DHS. For NYPD it ties the baseline (0.561 vs 0.558), and an NYPD-only model is no better (0.578), so
  NYPD has no separate segment.

## textclf-tfidf-lr-v1 (complaint text to problem type)

- **Does:** free-text complaint → top-3 problem types (40 classes) and their usual agency.
- **Training text:** synthetic. 8,000 template rows (deterministic, also the no-LLM mode) and 4,000 Gemini
  free-tier rows (`gemini-3.5-flash-lite`). NYC 311 publishes no citizen-written text.
- **Result (trusted, 186 hand-written complaints, 33 classes):** macro-F1 **0.414**, accuracy 0.511, top-3 0.758,
  agency accuracy 0.613, ECE 0.120. 30.1% of texts clear the 0.5 confidence threshold, and 76.8% of those are right;
  the rest go to human triage. Training on template text only scores 0.357. Same-source holdout accuracy (0.98) is
  inflated and must not be quoted.
- **Rebuilding:** the shipped model and its class list predate the one-spelling rule (24 Dec 2026). A class list built
  now gives heat and housing types more location names; trained on it, with the same Gemini rows, macro-F1 is 0.427
  (template text only: 0.346). The shipped model stays, because choosing between them on the test set would be tuning.
- **Limits:** 7 classes have no test rows (including `WATER LEAK`, indoor leaks), and noise types have 1–4 rows each, so those boundaries are thinly
  measured. Most errors land outside the right boundary group rather than on its other side. Cross-generator checks (still
  synthetic): trained on templates and tested on Gemini text, macro-F1 0.550 and agency accuracy 0.685; trained on
  Gemini and tested on templates, 0.714 and 0.836. Expect real text to score nearer these than the holdout.
- **Safety:** user text goes only to TF-IDF; it is never sent to Gemini and is not logged. Below 0.5 probability
  the result is marked "needs human triage".

## anomaly EWMA (unusual weekly increases)

- **Does:** flags community board × category weeks far above an EWMA (span 8) of earlier weeks, on de-duplicated
  counts (same type within ~11 m and 3 days).
- **Result:** at a 1% false-alarm rate, recall on injected spikes of 4 / 8 / 16 × √expected is 0.22 / 0.75 / 0.93
  (trailing z-score baseline 0.18 / 0.69 / 0.93). 1,315 alerts since 2025-01; 0.72–0.93% of series-weeks per borough.
- **Limits:** counts are complaints, not problems; reporting rates differ by area. Building-level de-duplication
  also merges different apartments in one building. Known-event checks (2020–2021) need data that is not ingested.

## Report search (RAG over the Mayor's Management Report)

- **Does:** question → the 3 best page excerpts of `2026_mmr.pdf` with citations; optional Gemini prose that must cite
  them, may not add numbers, and may refuse or ask which figure is meant.
- **Retrieval:** 0.7 × local embedding cosine (bge-small, ONNX) + 0.3 × TF-IDF cosine; refuses below 0.50.
- **Scores:** tuned on the owner's 54 questions (hit@5 0.750, off-topic refused 10/10, in-sample). Held-out 128
  questions, never tuned on: hit@1/3/5 0.716 / 0.879 / 0.897; report figures shown 51% (excerpts) and 73% (Gemini);
  unanswerable or ambiguous refused 8/12 with Gemini, 1/12 by the score floor alone.
- **Limits:** the held-out questions were drafted by an LLM and are easier than the owner's (crisp single-fact
  wording); text-only answers are scored on retrieval only; a table-vs-narrative conflict was not surfaced; the
  number check rejects some correct answers that write years as "2025" where the page says "FY25".

## Priority tiers (rule, not a model)

- P1 = hazard problem type (`config.HAZARD_TYPES`, 11 types reviewed 28 Nov 2026 against 2025 descriptors, any
  letter case), P2 = SLA
  risk ≥ 0.25 or a recent hotspot, P3 = rest. In a replay of March 2025, tiered ordering cut breaches from 38.6% (FIFO)
  to 31.8% when capacity was 5% short, but a simple earliest-deadline rule did better at nominal capacity (17.7% vs
  18.8%).
  Simulation only; see `reports/sim_eval.json` for assumptions.
