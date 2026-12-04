# CityOps AI — run, evaluate and improve (step by step)

This guide covers four things:

1. How to run the project, from an empty machine to the web frontend.
2. What each page does, who uses it and how.
3. How to add questions and complaints, retrain, re-test and read the new scores, without changing
   anything in `src/cityops/`.
4. What the expanded evaluation from 4 Dec 2026 found.

All commands are for Windows PowerShell and run from the repository root.

---

## 1. Run the project

### 1.1 One-time setup

```powershell
python -m venv .venv
```

```powershell
.venv\Scripts\pip install -c constraints.txt -e ".[dev,ui]"
```

Copy `.env.example` to `.env`. Every key is optional:

| Key | What it unlocks | Without it |
|---|---|---|
| `SOCRATA_APP_TOKEN` | Faster NYC Open Data downloads | The 2022+ pull takes about an hour |
| `GEMINI_API_KEY` | Gemini router, Gemini briefing prose, Gemini report answers, Gemini synthetic training text | Keyword, template and extractive modes still work |

**Privacy:** on the Gemini free tier, Google may use what you send. Only public fields, synthetic prompts,
public report excerpts and your typed questions are sent. Never type personal data in Gemini mode.

### 1.2 Build the data and models (first run, roughly 1–2 hours)

Run these in order. Each step reads what the step before it wrote.

```powershell
.venv\Scripts\python -m cityops.ingest backfill --start 2022-01 --end 2026-10
```

```powershell
.venv\Scripts\python -m cityops.silver
```

```powershell
.venv\Scripts\python -m cityops.features
```

```powershell
.venv\Scripts\python -m cityops.baselines
```

```powershell
.venv\Scripts\python -m cityops.duration
```

```powershell
.venv\Scripts\python -m cityops.anomaly
```

```powershell
.venv\Scripts\python -m cityops.sim --month 2025-03
```

```powershell
.venv\Scripts\python -m cityops.textclf classes
```

```powershell
.venv\Scripts\python -m cityops.textclf generate --source template
```

```powershell
.venv\Scripts\python -m cityops.textclf train --sources template,gemini
```

What each step does:

| Step | Writes | Purpose |
|---|---|---|
| `ingest backfill` | `data/raw/month=YYYY-MM/*.parquet` | Monthly pulls from NYC Open Data (`erm2-nwe9`), with a manifest and a count check |
| `silver` | `data/cityops.duckdb` (`silver_requests`) | De-duplication, NULL clean-up, durations, `duration_quality` flags, category mapping |
| `features` | feature tables in DuckDB | Backlog and volume features, as known when each request was created |
| `baselines` | `reports/baseline_eval.json` | Routing and duration baselines that the models must beat |
| `duration` | `data/models/duration-hgb-v1.joblib`, `reports/duration_eval.json` | Resolution-time and SLA-risk models |
| `anomaly` | `anomalies` table, `reports/anomaly_eval.json` | Weekly EWMA hotspots, tested with injected spikes |
| `sim` | `reports/sim_eval.json` | Queue replay: FIFO vs tiered vs deadline-first |
| `textclf classes / generate / train` | `data/synthetic/*`, `data/models/textclf-*.joblib`, `reports/textclf_eval.json` | Complaint-text classifier |

Policy documents (RAG): download the Fiscal 2026 Mayor's Management Report in a browser into `data/rag/`
(nyc.gov blocks scripted downloads), then build the index:

```powershell
.venv\Scripts\python -m cityops.rag index
```

### 1.3 Start the app

```powershell
.venv\Scripts\python -m uvicorn cityops.api:app
```

| Address | What |
|---|---|
| http://127.0.0.1:8000/ | **Web frontend** (`web/`): home map plus the five workspaces |
| http://127.0.0.1:8000/docs | API documentation (FastAPI) |

The web frontend is plain HTML, CSS and JavaScript with no build step, and FastAPI serves it from `web/`.
The map needs an internet connection for its base tiles (OpenFreeMap) and the MapLibre library (unpkg). Every
other page works with the API alone. The older Streamlit UI still works:
`.venv\Scripts\streamlit run ui/app.py`.

Docker: run `docker compose build`, then `docker compose up`. The image now copies `web/`, so the frontend is at
http://127.0.0.1:8000/. DuckDB allows only one writer, so stop the API before you re-run any pipeline step.

### 1.4 Tests

```powershell
.venv\Scripts\python -m pytest -q
```

---

## 2. The pages

**Who the users are:** city operations staff, meaning 311 dispatchers, agency triage officers, operations
managers, analysts and model owners. NYC residents are the source of the data, not the users. To report a
problem, residents use 311. For emergencies they call 911. There are no user accounts: names typed in the
triage queue are recorded as entered.

**Layout:** an icon rail on the left links to every page. The small round button at the bottom right
switches between dark and light themes on every page, including the rail and the map, and the site remembers
your choice. Triage, Assistant, Analytics and Quality open with three rows, **Aim · Who uses it · How to use
it**. Every table has a one-line description, and a legend explains its columns. Analytics, Quality and
Models end with a **Limitations** card; the Models card lists every project-wide limitation.

### Home (`#/`)

- **Aim:** give an overview of the site and of where 311 demand sits in the city.
- **Features:**
  - The map fills the right two-thirds of the screen. It shows streets, labels and building footprints, and
    3-D buildings at street zoom.
  - A square grid of about 1 km cells covers NYC and spills slightly into New Jersey, Westchester and Nassau.
    The grid lines fade out towards its border.
  - Each cell is coloured on a continuous violet scale with five stops at the 0th, 25th, 50th, 75th and
    100th percentile of cell counts: `#F5F3FF → #C4B5FD → #7C3AED → #4C1D95 → #120A2A` from fewest to most,
    in both themes. Cells with fewer than 10 requests are hidden to reduce noise.
    **Heatmap** in the map card hides or shows the cells.
  - Dark mode copies the Google Maps night palette. Light mode is an ArcGIS-style grey canvas, a step darker.
  - A translucent glass panel on the left third explains what the site does and shows snapshot numbers. It
    also lists open requests per borough (click a borough to fly there), links to each workspace, says who the
    site is for, and describes the four-step pipeline.
- **How:** pick a period and a category in the map card at the top right. Hover a cell to see its count and
  busiest category. Click a cell to zoom to street level. Press **A** or **D** to rotate the map left or
  right. Use **Reset view** to see the whole city again. The map keeps its position while you visit other
  pages.

### Triage queue (`#/triage`)

- **Aim:** turn incoming requests into an ordered, explained worklist. A person makes every routing decision.
- **Who:** 311 dispatchers and agency triage officers.
- **Features:**
  - The queue is sorted by priority tier (P1, P2, P3), then by the model's breach risk.
  - Each ticket shows the suggested agency and its historical share. Under 80% the ticket is flagged
    "needs human triage".
  - A side panel shows the ticket's reasons, the moves allowed from its current state (the state machine), and
    its append-only audit log.
  - A free-text classifier runs locally (TF-IDF, no LLM).
  - You can replay a past day as new tickets.
- **How:** import a day, filter by state, click a ticket, then approve, reject (a reason is required), assign,
  start, resolve or escalate.

### Assistant (`#/assistant`)

- **Aim:** answer operational questions in plain English, with no free-form SQL and no invented numbers.
- **Who:** operations managers, supervisors and analysts.
- **Features, one tab each:**
  1. **Ask the data.** A router maps the question to one of six tested functions, validates the arguments, and
     shows the function, the arguments and the rows behind the answer. Off-topic and unsafe questions are
     refused.
  2. **Weekly briefing.** A template or Gemini prose. Gemini prose is rejected if it contains a number that is
     not in the data.
  3. **Policy documents.** Cited search over the Mayor's Management Report. Extractive mode quotes pages.
     Gemini mode rephrases with `[n]` citations and a number check. Either mode refuses when nothing matches.
- **How:** pick a tab and a mode, then type a question or click an example chip.

### Analytics (`#/analytics`)

- **Aim:** give a shared, period-based view of demand and performance.
- **Who:** operations managers, planners, and borough or community-board liaisons.
- **Features:**
  - A period bar offers **Last 6 months · Month · Quarter · Year**, with a picker for which one. Every tile,
    chart and table under the bar follows the chosen period.
  - The tiles show total requests, the change against the previous period, the largest category and the
    busiest borough. A period cut short by the end of the data is compared with the same number of days one
    period earlier.
  - An interactive line chart shows the seven largest categories plus Other. Hover to see every series at that
    date. Click a legend item to hide a category. Arrow keys also move the crosshair. Weekly charts draw only
    complete Monday-to-Sunday weeks.
  - Bars show requests by borough. A table shows agency resolution P50 and P90 for the period.
  - The backlog table (at snapshot end) can be grouped by borough, community board, council district or
    precinct. The hotspots table shows unusual weekly spikes and explains its score.
- **How:** choose a period, then read down the page. A category keeps the same colour in every period.

### Data quality (`#/quality`)

- **Aim:** show how much of each agency's resolution-time data can be trusted.
- **Who:** analysts and model owners, and managers who quote durations.
- **Features:**
  - A 100% stacked bar per agency shows the share of each flag: valid, open, date only, midnight bulk, zero,
    negative, sentinel. Hover a bar for exact shares.
  - A legend defines every flag.
  - A full table also includes "created at midnight".
- **How:** blue is usable. Any other colour is excluded from benchmarks and models.

### Model evaluation (`#/models`)

- **Aim:** show honestly where each model beats its simple baseline, where it barely does, and which test sets
  you can trust.
- **Who:** model owners and reviewers, and anyone deciding whether to rely on a prediction.
- **Features:** two views of the same `reports/*.json`.
  - **Charts:** grouped bars per component. Blue is the model in use, grey is the baseline, and other colours
    are alternatives. Hover a bar for exact values.
  - **Numbers:** exact metrics in a monospace table with the difference to the baseline (Δ, green when better),
    and each raw report as syntax-highlighted JSON.
- **Components:**
  - duration and SLA risk
  - hotspot recall
  - queue simulation
  - text classifier (trusted, LLM-written and synthetic sets)
  - retraining experiment
  - assistant router (original vs added questions)
  - RAG retrieval and answer fact recall

---

## 3. Improve the evaluations without touching `src/`

Everything below changes **data files under `evals/`** and runs existing commands. `evals/run_extra.py`
imports the project's own functions to score subsets and variants. It writes new reports and changes no model.

### 3.0 Rules that keep the scores honest

1. **A test set is never used to choose anything.** Do not change `rag.MIN_SCORE`, `rag.DENSE_WEIGHT`,
   keyword rules, prompts or the training data because of a held-out score. If you tune on a set, it becomes a
   calibration set, so rename it and write new held-out questions.
2. **Text written by an LLM scores higher than text written by people** when the training text also came from
   an LLM. Keep LLM-written test text in its own file and label it untrusted.
3. **Every label is checked against its source.** For RAG rows, every number in `facts` must be printed on a
   cited page. The checker in 3.1 step 4 enforces this.
4. **Record provenance:** who wrote the rows, when, and how they were checked. Put it in `evals/README.md` and
   in a field on the row (`added`, `notes`, or the row id range).

### 3.1 Add RAG (report search) questions

**Files:** `evals/rag_questions.jsonl` is the calibration set (54 rows; the settings were tuned on it).
`evals/rag_heldout.jsonl` is the held-out set (170 rows; never tune on it).

1. **Find a fact in the PDF.** Read a page of `data/rag/2026_mmr.pdf` and pick a sentence with a number, for
   example the "In Fiscal 2026, …" lines under each agency's "How we performed".
2. **Find its page number** as the index sees it. Page numbers are the PDF viewer's, not the printed ones:

   ```powershell
   .venv\Scripts\python -m cityops.rag pages "HOPE Hotline" "96,755"
   ```

3. **Write the row** in your own words. Do not copy the sentence, because a copied question makes retrieval
   look better than it is. Append one JSON object per line:

   ```json
   {"id": "MMR171", "question": "How many calls did the HOPE hotline get last fiscal year?", "doc": "2026_mmr.pdf",
    "pages": [24], "answerable": true, "expected_behavior": "answer", "category": "factual_lookup",
    "difficulty": "easy", "tags": [], "ground_truth": "96,755 calls in Fiscal 2026.", "facts": ["96755"],
    "derived_numbers": []}
   ```

   - `facts` are numbers without commas (`"96755"`, `"71.2"`). Scoring strips commas from the answer text.
   - `expected_behavior` is one of:
     - `answer`: a normal question.
     - `correct_false_premise`: the question asserts something the report contradicts, for example "why did
       X rise" when it fell.
     - `abstain`: the report does not hold the answer. Set `answerable: false` and set `pages` to where the
       absence shows.
     - `ask_clarifying_question`: the question could mean several figures.
     - `surface_source_conflict`: the report disagrees with itself.
   - An off-topic question uses `"pages": []`.
   - A balanced batch has about 75% answerable, 10% false premise, 10% unanswerable and 5% ambiguous.
4. **Check every fact is printed on its pages** before you run anything. Paste this into a file such as
   `check_rows.py` (outside the repo is fine) and run it with the venv Python:

   ```python
   import json, re, collections, joblib
   idx = joblib.load("data/rag/index.joblib")
   pages = collections.defaultdict(str)
   for c in idx["chunks"]:
       pages[c["page"]] += " " + c["text"]
   for line in open("evals/rag_heldout.jsonl", encoding="utf-8"):
       r = json.loads(line)
       text = " ".join(pages[p] for p in r["pages"])
       nums = {n.replace(",", "") for n in re.findall(r"\d[\d,]*(?:\.\d+)?", text)}
       missing = [f for f in r["facts"] if f not in nums]
       if missing:
           print(r["id"], "facts not on cited pages:", missing)
   ```

   No output means every fact is grounded. Fix or drop any row it prints.
5. **Run the held-out evaluation.** This writes `reports/rag_eval_heldout.json`. The `gemini` answer mode
   sends the questions and public excerpts to Gemini, and the cache in `data/llm_cache/` makes reruns free.

   ```powershell
   .venv\Scripts\python -m cityops.rag eval --set heldout --answers extractive gemini
   ```

6. **Compare old and new rows separately.** This writes `reports/rag_heldout_split.json` and splits the 128
   original rows from the rows added after them:

   ```powershell
   .venv\Scripts\python evals/run_extra.py rag-split
   ```

7. **Re-run the calibration set** for reference. It should not change, because the settings did not change:

   ```powershell
   .venv\Scripts\python -m cityops.rag eval
   ```

8. **Read the metrics.**

   | Metric | Meaning |
   |---|---|
   | `hit@k` | Share of answerable questions with a right page in the top k |
   | `all_pages@5` | Every cited page is in the top 5 (needed for multi-page questions) |
   | `refused_correctly` | Unanswerable questions where retrieval returned nothing. Only off-topic questions get here: the score floor does not catch on-topic traps. |
   | `fact_recall` | Share of the `facts` the user is shown (extractive: the cited excerpts; gemini: the prose) |
   | `rows_with_all_facts` | Answers that show every fact |
   | `unanswerable_refused` (gemini) | Traps and ambiguous questions that Gemini declined, which is what you want |
   | `answerable_refused` | Real questions that were declined, which is a cost |
   | `gemini_answers_rejected` | Gemini prose thrown away because it cited a missing excerpt or a number that is not in the excerpts. The extractive answer was shown instead. |

### 3.2 Add assistant (router) questions

**File:** `evals/assistant_golden.jsonl`. Rows without `"added"` are the original 50, which were written
together with the keyword rules, so their score is in-sample. Rows with `"added": "YYYY-MM-DD"` are held-out
for the keyword rules.

1. Write a question the way a manager would phrase it, then the function and arguments a correct router
   should choose:

   ```json
   {"question": "Which precincts have the most open noise tickets?", "tool": "unresolved_by_area",
    "args": {"area": "police_precinct", "category": "noise"}, "added": "2026-12-04"}
   ```

   - `tool` is one of `volume`, `unresolved_by_area`, `open_past_sla`, `agency_resolution_stats`,
     `benchmark`, `hotspots`, or `null` for a question that must be refused (personal data, changing data,
     off-topic, forecasts).
   - `args` lists only what the question requires. Scoring checks those keys and ignores extra ones. Dates are
     `YYYY-MM-DD` and `end` is exclusive. Categories use the taxonomy names (`heat_hot_water`, `health` for
     rodents, `signals_lights`, and so on).
2. Run the evaluation. The keyword mode is local. The gemini mode sends only the questions.

   ```powershell
   .venv\Scripts\python -m cityops.assistant eval --mode keyword
   ```

   ```powershell
   .venv\Scripts\python -m cityops.assistant eval --mode gemini
   ```

3. Split the scores into original and added. This writes `reports/assistant_split_<mode>.json` with the
   failures from the added rows:

   ```powershell
   .venv\Scripts\python evals/run_extra.py assistant --mode keyword
   ```

4. **Read the failures, but do not fix the rules to pass them.** A fix to `keyword_route` is a code change.
   After it, these rows are in-sample, so write a fresh `added` batch to measure the fix.

### 3.3 Add complaint texts

There are two files, and the difference matters:

| File | Who writes it | Trusted? |
|---|---|---|
| `evals/handwritten_complaints.csv` (186 rows) | **A person, by hand.** Never an LLM, never sent to Gemini | **Yes.** This is the only real accuracy number. |
| `evals/llm_complaints.csv` (117 rows, 4 Dec 2026) | An LLM (Claude), labelled by hand | **No.** Use it as a stress test and to compare variants. |

1. **Hand-written rows** (`text,complaint_type,notes`):
   - `complaint_type` must match a class in `data/synthetic/classes.json` exactly.
   - Write like residents do: short, misspelled, angry, vague, mixed.
   - Cover the boundary pairs in `evals/README.md` with at least 10 rows each.
   - Put no names, phone numbers or addresses in a row.
   - Note the date and reason in `notes` when you change the file after a model was tuned.
2. **LLM rows** go only in `evals/llm_complaints.csv`, with `notes` saying who wrote them and when.
3. Score the saved model on both sets. This writes `reports/textclf_eval_llm.json`:

   ```powershell
   .venv\Scripts\python evals/run_extra.py textclf
   ```

4. Read `type_accuracy`, `type_macro_f1` (every class counts equally), `type_top3_accuracy`,
   `agency_accuracy`, `coverage_at_threshold` (share confident enough to skip human triage), and
   `accuracy_when_accepted`. A wide gap between the two sets measures how much LLM-style text inflates scores.

### 3.4 Retrain on new or different training data

The model is TF-IDF plus logistic regression on **synthetic** text: deterministic templates and Gemini-written
complaints.

1. **Compare variants without overwriting the model.** This writes `reports/textclf_ablation.json`. It trains
   each variant in memory on the same 80% split and scores it on both test sets: template only, gemini only,
   both (production), and twice the templates plus gemini.

   ```powershell
   .venv\Scripts\python evals/run_extra.py ablation
   ```

2. **Generate more or different synthetic text.** More Gemini text needs the key and uses quota. The cache
   makes repeats free.

   ```powershell
   .venv\Scripts\python -m cityops.textclf generate --source gemini --per-class 200
   ```

   ```powershell
   .venv\Scripts\python -m cityops.textclf generate --source template --per-class 200
   ```

3. **Choose a variant on a validation set, not on the hand-written test set.** The honest approach is to split
   off part of the hand-written rows (or write a second small person-written set) for choosing. Then report the
   final number once on the untouched rows. The ablation table is for reading. Picking its best row and quoting
   that row's hand-written score tunes on the test set.
4. **Retrain.** This overwrites `data/models/textclf-tfidf-lr-v1.joblib` and `reports/textclf_eval.json`:

   ```powershell
   .venv\Scripts\python -m cityops.textclf train --sources template,gemini
   ```

5. Re-run `evals/run_extra.py textclf`. The API notices the new model file (its cache is keyed on the file's
   size and time), so there is no need to restart it.

### 3.5 Refresh with newer 311 data

1. Pull the new months, then rebuild in order:

   ```powershell
   .venv\Scripts\python -m cityops.ingest backfill --start 2026-11 --end 2026-11
   ```

   ```powershell
   .venv\Scripts\python -m cityops.silver
   ```

   Then run `features`, `anomaly`, and any model step you want refreshed.
2. The chronological splits live in `config.SPLITS`. Moving them is a code change and makes old and new scores
   incomparable, so keep them fixed unless you are starting a new evaluation round.
3. Re-run the evaluations you care about. The Model evaluation page and `/api/v1/evaluation/summary` read
   `reports/*.json` on every request. Refresh the browser to see new scores.

### 3.6 Publish the new scores

1. Update the results table in `README.md` and the numbers in `docs/model_cards.md`.
2. Rebuild the static demo snapshot with `.venv\Scripts\python -m cityops.export_demo`.
3. Run the tests: `.venv\Scripts\python -m pytest -q`.
4. Commit the changed `evals/` and `reports/` files together, so every number has its data next to it.

---

## 4. Results of the 4 Dec 2026 round

New rows:

- RAG held-out: 42 (`MMR129`–`MMR170`), all facts checked against the PDF.
- Assistant: 32 (`"added": "2026-12-04"`).
- LLM-written complaints: 117 (new file).

Settings, rules and the saved models are unchanged.

### Report search (RAG), held-out set, 128 → 170 questions

| Set | n answerable | hit@1 | hit@3 | hit@5 | all_pages@5 | Extractive fact recall |
|---|---|---|---|---|---|---|
| Calibration (tuned on, unchanged) | 44 | 0.55 | 0.70 | 0.75 | 0.57 | — |
| Held-out, original 128 | 116 | 0.72 | 0.88 | 0.90 | 0.87 | 0.51 |
| Held-out, 42 added | 37 | 0.78 | 0.95 | 0.95 | 0.95 | 0.73 |
| **Held-out, all 170** | **153** | **0.73** | **0.90** | **0.91** | **0.89** | **0.57** |

Gemini answers on all 170:

- Fact recall is **0.72** (extractive 0.57). The answer shows every figure in 0.58 of rows (extractive 0.46).
- Gemini declines **11 of 17** unanswerable or ambiguous questions (before: 8 of 12).
- It also declines 11 answerable ones (2 for extractive).
- 34 Gemini answers were rejected by the number and citation check and fell back to quotes.

How to read this:

- The added rows score slightly higher because they are mostly single-page, single-number lookups. The
  original set has more multi-hop questions. The combined number is the one to quote.
- The off-topic trap "What will the subway fare be in 2030?" was **not** refused by retrieval: a passage
  scored above the 0.50 floor. The floor catches only clearly unrelated questions, and on-topic traps need the
  Gemini answer step.

### Assistant router, 50 → 82 questions

| Questions | Keyword: tool + arguments | Keyword: refused when it should | Gemini: tool + arguments | Gemini: refused when it should |
|---|---|---|---|---|
| Original 50 (written with the rules, so in-sample for keyword) | 1.00 | 1.00 | 0.85 | 1.00 |
| **Added 32 (held-out)** | **0.81** | **0.83** | **0.77** | 1.00 |
| All 82 | 0.92 | 0.94 | 0.82 | 1.00 |

Failures in the added rows show where the keyword rules break:

- "precincts … open noise tickets" was sent to `volume`, because "precinct" is plural and "open tickets"
  does not match the backlog pattern.
- "council districts still have the most open parking complaints" was refused.
- "abnormal complaint surges" was refused: no word in the hotspot list matched.
- "tickets past the simulated SLA" by council district was refused.
- "Snow complaints … by week" was refused.
- "How many potholes will there be next year?" was answered as a count instead of being refused as a
  forecast.

These are honest held-out failures. Fixing them is a code change, so measure any fix on a new batch.

Gemini always picks the right function and refuses every out-of-scope question. It loses points on
**arguments**: it drops the borough or the year ("Damaged Tree in Queens" was sent without `borough`), and it puts
category words or the whole question into `complaint_type` ("rodent", "Top complaint types in Queens in 2025").

**Prompt-order fix (4 Dec 2026):** `assistant.vocab()` used to read categories with `SELECT DISTINCT category` and
no `ORDER BY`. The category list in the Gemini prompt changed order on every run, so the disk cache never hit and
Gemini scores drifted between runs (0.76 and 0.79 on the same 82 questions). Both vocabulary queries are now
sorted (`ORDER BY 1`; complaint types still put the most frequent first, with ties broken by name). Prompts are
identical across runs, so repeat runs come from the cache and give the same score. The numbers above are from
after the fix.

### Text classifier

| Test set | n | Accuracy | Macro-F1 | Top-3 | Agency |
|---|---|---|---|---|---|
| **Hand-written (trusted)** | 186 | **0.51** | **0.41** | 0.76 | 0.61 |
| LLM-written (untrusted, new) | 117 | 0.80 | 0.82 | 0.93 | 0.89 |
| Synthetic hold-out (inflated) | 2,400 | 0.98 | 0.98 | 1.00 | 0.99 |

LLM-written complaints score about 30 points higher than real-style hand-written ones, even though they were
written to be messy. That confirms the rule in 3.0: only the hand-written set measures real accuracy.

Retraining experiment (in memory; the saved model is unchanged):

| Training data | Rows | Hand-written accuracy | Hand-written macro-F1 | LLM-set accuracy |
|---|---|---|---|---|
| Template only | 6,400 | 0.41 | 0.36 | 0.51 |
| Gemini only | 3,200 | 0.49 | 0.41 | 0.78 |
| **Template + Gemini (production)** | 9,600 | **0.51** | **0.41** | 0.80 |
| Twice the templates + Gemini | 16,000 | 0.47 | 0.39 | 0.81 |

More template text **hurts**: templates swamp the more natural Gemini text. The next gain is more varied,
natural training text (more Gemini styles or paraphrases), not more of the same templates. Choose that change
on a validation split, as 3.4 step 3 describes.

---

## 5. Files added or changed in this round

| Path | Change |
|---|---|
| `evals/rag_heldout.jsonl` | +42 rows (`MMR129`–`MMR170`) |
| `evals/assistant_golden.jsonl` | +32 rows tagged `"added": "2026-12-04"` |
| `evals/llm_complaints.csv` | New: 117 LLM-written complaints (untrusted) |
| `evals/run_extra.py` | New: subset, variant and extra-set scoring using the project's own functions |
| `reports/*.json` | Re-run RAG and assistant reports; new `assistant_split_*`, `rag_heldout_split`, `textclf_eval_llm`, `textclf_ablation` |
| `src/cityops/config.py` | The new report names are added to `REPORTS`, so the API serves them |
| `src/cityops/assistant.py` | `vocab()` now returns sorted lists, giving a stable Gemini prompt and working cache (test: `test_vocab_order_is_stable`) |
| `src/cityops/metrics.py`, `api.py` | New `/api/v1/analytics/grid` (about 1 km cells, cells under 10 requests suppressed); `web/` mounted at `/` |
| `web/` | New frontend: `index.html`, `app.css`, `app.js` (router and pages), `charts.js`, `map.js`, `util.js` |
| `Dockerfile` | Copies `web/` |
| `tests/test_api.py` | Grid endpoint test |
