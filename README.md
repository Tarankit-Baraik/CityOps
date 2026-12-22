<img src="docs/readme/banner.webp" width="100%" alt="CityOps AI. Every complaint, routed, ranked and measured. New York drawn as 829 columns, one per square kilometre, each as tall as its number of 311 requests from May to October 2026.">

<div align="center">

# CityOps AI

**Decision support for New York's 311 requests.**<br>It suggests the agency, estimates the deadline risk and flags unusual spikes. A person approves every routing decision.

[![CI](https://github.com/Tarankit-Baraik/CityOps/actions/workflows/ci.yml/badge.svg)](https://github.com/Tarankit-Baraik/CityOps/actions/workflows/ci.yml) ![Python 3.12+](https://img.shields.io/badge/python-3.12+-7c3aed?labelColor=242424) ![16.8M requests, 2022 to 2026](https://img.shields.io/badge/requests-16.8M,_2022_to_2026-7c3aed?labelColor=242424) ![LLM key optional](https://img.shields.io/badge/LLM_key-optional-7c3aed?labelColor=242424)

[Watch](#watch) • [Features](#what-it-does) • [Screens](#screens) • [Results](#results) • [Run it](#run-it) • [Docs](#docs)

</div>

> [!IMPORTANT]
> An independent project, not affiliated with the City of New York. 311 is for non-emergencies: in an emergency, call 911.

<img src="docs/readme/strip-heat_hot_water.svg" width="100%" alt="">

## Watch

<a href="docs/readme/promo.mp4?raw=true"><picture><source media="(prefers-reduced-motion: reduce)" srcset="docs/readme/promo-still.webp"><img src="docs/readme/promo-preview.webp" width="100%" alt="Silent preview of the promo: the request map of New York, a dive to street level in Midtown, then the triage and analytics pages."></picture></a>

<div align="center"><b><a href="docs/readme/promo.mp4?raw=true">Download the full promo</a></b> (45 s with sound, 10 MB)</div>

<br>

<a href="docs/readme/walkthrough.mp4?raw=true"><img src="docs/readme/walkthrough-poster.webp" width="100%" alt="Download the product walkthrough video, 1 minute 52 seconds."></a>

<div align="center"><b><a href="docs/readme/walkthrough.mp4?raw=true">Download the walkthrough</a></b> (1 min 52 s, 9 MB)<br>0:06 Home • 0:16 Map • 0:30 Triage • 0:44 Assistant • 1:00 Analytics • 1:16 Data quality • 1:26 Model evaluation</div>

<br>

<img src="docs/readme/strip-noise.svg" width="100%" alt="">

## The problem

311 data looks ready to model. It isn't.

<table>
<tr>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/closed.svg" width="26" align="absmiddle" alt="">&nbsp; Closed isn't resolved</h3>
The Department of Buildings records 87.7% of its closures as a date with no time. Every row gets a quality flag, and models train on valid rows only.
<br><br></td>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/duplicate.svg" width="26" align="absmiddle" alt="">&nbsp; Complaints aren't problems</h3>
32.5% of requests repeat a nearby one of the same type within 3 days. Hotspots remove these repeats before they count.
<br><br></td>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/text.svg" width="26" align="absmiddle" alt="">&nbsp; There is no complaint text</h3>
NYC publishes only coded values. The text classifier learns from synthetic complaints and is tested on 186 written by hand.
<br><br></td>
</tr>
</table>

## What it does

<table>
<tr>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/route.svg" width="26" align="absmiddle" alt="">&nbsp; Suggests the agency</h3>
From the problem type and 12 months of history. Unclear cases are marked for a person.
<br><br></td>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/risk.svg" width="26" align="absmiddle" alt="">&nbsp; Estimates the risk</h3>
Typical resolution time and the chance of missing a simulated deadline, using only what is known at intake.
<br><br></td>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/triage.svg" width="26" align="absmiddle" alt="">&nbsp; Ranks the queue</h3>
P1 for hazards, P2 for high risk or a recent hotspot, P3 for the rest. Each ticket shows why.
<br><br></td>
</tr>
<tr>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/approve.svg" width="26" align="absmiddle" alt="">&nbsp; Leaves you in charge</h3>
Nothing is routed until a person approves it. Every move goes to an append-only audit log.
<br><br></td>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/hotspot.svg" width="26" align="absmiddle" alt="">&nbsp; Spots the unusual</h3>
Weekly spikes by community board and category, measured against that area's own past.
<br><br></td>
<td width="33%" align="center" valign="top"><br>
<h3><img src="docs/readme/icons/assistant.svg" width="26" align="absmiddle" alt="">&nbsp; Answers with sources</h3>
Data questions run fixed, tested queries. Policy answers cite the page of the Mayor's Management Report.
<br><br></td>
</tr>
</table>

<img src="docs/readme/strip-water_sewer.svg" width="100%" alt="">

## Screens

| Triage queue | Report search |
|:---:|:---:|
| <img src="docs/readme/shot-triage.webp" alt="Triage queue sorted by priority tier and breach risk, with one ticket open: suggested agency, reasons, approval form and audit log."> | <img src="docs/readme/shot-assistant.webp" alt="A question about the pothole repair target, answered with numbered quotes that link to report pages."> |
| **Analytics** | **Data quality** |
| <img src="docs/readme/shot-analytics.webp" alt="Weekly requests by category as a line chart, requests by borough and agency resolution times."> | <img src="docs/readme/shot-quality.webp" alt="Stacked bars showing how much of each agency's duration data is valid, open, date only or otherwise unusable."> |

## Results

Each score below comes from data the model never trained on, next to the simple baseline it has to beat. Where the baseline wins, the chart says so.

<img src="docs/readme/results.webp" width="100%" alt="CityOps against baselines. Deadline-breach risk AUC 0.71 against 0.49. Spikes caught 0.75 against 0.69. Right problem type in the top 3, 0.76 against 0.66. Question to query: Gemini router 0.77, keyword rules 0.81. Simulated missed deadlines with 5% less capacity: tiers 31.3%, earliest deadline 36.8%, arrival order 38.6%. At normal capacity: tiers 18.8%, earliest deadline 17.7%, arrival order 21.0%.">

<details>
<summary><b>All the numbers</b></summary>

<br>

| Component | Model | Baseline |
|---|---|---|
| Agency from problem type, accuracy | 0.995 lookup (almost solved by the problem type alone) | |
| Typical duration, MAE on log1p(hours) | **0.750** | 0.784 segment median |
| Deadline-breach risk, AUC / Brier | **0.706 / 0.1072** | 0.487 / 0.1092 segment rate |
| Hotspots, recall at 1% false alarms (spike of 8×√mean) | **0.75** | 0.69 trailing z-score |
| Queue simulation, breaches with 5% less capacity | **31.3%** tiered | 38.6% FIFO, 36.8% deadline first |
| Queue simulation, breaches at normal capacity | 18.8% tiered | 21.0% FIFO, **17.7%** deadline first |
| Text classifier, 186 hand-written complaints: macro-F1 / accuracy / top 3 / agency | **0.41 / 0.51 / 0.76 / 0.61** template + Gemini text | 0.36 / 0.41 / 0.66 / 0.55 template text only |
| Text classifier, 117 LLM-written complaints (untrusted: same style as the training text) | 0.82 / 0.80 / 0.93 / 0.89 | |
| Assistant router, tool and arguments correct, 50 original questions | 0.85 Gemini | **1.00** keyword rules (in-sample: written with the questions) |
| Assistant router, 32 questions added later | 0.77 Gemini | **0.81** keyword rules, which refused 5 of 6 out-of-scope questions |
| Report search, right page in top 1 / 3 / 5, 44 answerable questions (tuned on) | **0.55 / 0.70 / 0.75** hybrid, refused 10 of 10 off-topic | 0.41 / 0.59 / 0.66 TF-IDF only, refused 5 of 10 |
| Report search, 170 held-out questions, top 1 / 3 / 5 | 0.73 / 0.90 / 0.91 | |
| Report search, held-out: report figures shown | 0.57 quotes, **0.72** Gemini, which refuses 11 of 17 unanswerable | |

The test year is 2025 for duration, risk and routing. The duration gain is small. Per-borough errors and caveats are in the [model cards](docs/model_cards.md); raw outputs are in [`reports/`](reports).

</details>

<img src="docs/readme/strip-snow_ice.svg" width="100%" alt="">

## How it works

```mermaid
flowchart LR
  A["NYC Open Data<br/>16.8M requests"] --> B["Monthly Parquet<br/>counts reconciled"] --> C[("DuckDB<br/>quality flags")]
  C --> D["Features known<br/>at intake"] --> E["Duration, risk<br/>and hotspot models"] --> G["FastAPI"]
  C --> F["Fixed, tested<br/>metric queries"] --> G
  R["Mayor's Management<br/>Report"] --> S["Search with<br/>page citations"] --> G
  G --> W["Web app"] --> P{"A person<br/>approves"} --> L[("Audit log")]
  classDef key fill:#7c3aed,stroke:#a78bfa,color:#ffffff
  class P,L key
```

| Layer | Built with | Role |
|---|---|---|
| **Data** | <img src="https://cdn.simpleicons.org/duckdb/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;DuckDB<br><img src="https://cdn.simpleicons.org/apacheparquet/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;Parquet | Pinned snapshots, de-duplication, duration flags and point-in-time features |
| **Models** | <img src="https://cdn.simpleicons.org/scikitlearn/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;scikit&#8209;learn<br><img src="https://cdn.simpleicons.org/pandas/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;pandas | Gradient boosting for duration and risk, EWMA for hotspots, TF-IDF for text |
| **Search** | <img src="https://cdn.simpleicons.org/onnx/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;ONNX | Local `bge-small` embeddings with TF-IDF; refuses when no passage scores 0.50 |
| **Service** | <img src="https://cdn.simpleicons.org/fastapi/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;FastAPI<br><img src="https://cdn.simpleicons.org/sqlite/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;SQLite | API, ticket workflow and audit log |
| **Web** | <img src="https://cdn.simpleicons.org/javascript/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;JavaScript<br><img src="https://cdn.simpleicons.org/maplibre/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;MapLibre | Plain JavaScript with no build step, 3-D map |
| **Optional LLM** | <img src="https://cdn.simpleicons.org/googlegemini/8B5CF6" width="20" align="absmiddle" alt="">&nbsp;Gemini | Routes questions and rewrites prose; answers with a number not found in the source are rejected |

## Run it

You need Docker Desktop. No API keys are required. This loads three months of data:

```powershell
docker compose build
docker compose run --rm api python -m cityops.ingest backfill --start 2025-01 --end 2025-03
docker compose run --rm api sh -c "python -m cityops.silver && python -m cityops.features && python -m cityops.anomaly"
docker compose up
```

Open http://127.0.0.1:8000 for the app, or http://127.0.0.1:8000/docs for the API. Stop the app before you re-run a pipeline step, because DuckDB allows one writer per file.

<details>
<summary><b>Run without Docker, with the full 2022+ data and models</b></summary>

<br>

```powershell
python -m venv .venv
.venv\Scripts\pip install -c constraints.txt -e ".[dev]"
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

The download takes about an hour. It needs about 0.6 GB for raw Parquet and 1.5 GB for DuckDB. The map loads its tiles from the internet; every other page works offline.

</details>

<details>
<summary><b>Optional keys: faster downloads and Gemini</b></summary>

<br>

Copy `.env.example` to `.env`, fill in the keys you have and delete the lines you don't use.

- `SOCRATA_APP_TOKEN` raises the NYC Open Data rate limit.
- `GEMINI_API_KEY` turns on the Gemini modes. On the free tier Google may use what you send, so only public fields, synthetic prompts and the questions you type go to it. Don't type personal data.

With a Gemini key you can add LLM-written training text and retrain:

```powershell
.venv\Scripts\python -m cityops.textclf generate --source gemini --per-class 100
.venv\Scripts\python -m cityops.textclf train --sources template,gemini
```

</details>

<details>
<summary><b>Search the Mayor's Management Report</b></summary>

<br>

nyc.gov blocks scripted downloads. Save the [Fiscal 2026 report](https://www.nyc.gov/assets/operations/downloads/pdf/mmr2026/2026_mmr.pdf) from a browser into `data/rag/`, then build the index and ask:

```powershell
.venv\Scripts\python -m cityops.rag index
.venv\Scripts\python -m cityops.rag ask "What share of potholes were repaired within 15 days?"
.venv\Scripts\python -m cityops.rag eval
```

The first index downloads the embedding model (`BAAI/bge-small-en-v1.5`, about 65 MB) into `data/models/embed`. After that, search runs offline.

</details>

<details>
<summary><b>Tests and the static demo</b></summary>

<br>

The tests use fixtures and need no network:

```powershell
.venv\Scripts\python -m pytest -q
```

`demo/` is a frozen snapshot that needs no backend. Rebuild its data, then open http://127.0.0.1:8600:

```powershell
.venv\Scripts\python -m cityops.export_demo
.venv\Scripts\python -m http.server 8600 --bind 127.0.0.1 --directory demo
```

</details>

<img src="docs/readme/strip-trees.svg" width="100%" alt="">

## Docs

| Read | For |
|---|---|
| [Guide](docs/GUIDE.md) | Every page of the app, adding evaluation questions, retraining and reading the scores |
| [Data semantics](docs/data_semantics.md) | What each figure means, duration flags and which fields a model may use |
| [Model cards](docs/model_cards.md) | What each model does, its numbers and its limits |
| [Evaluation sets](evals/README.md) | Where each test set came from |
| [Project plan](first_master_cityops_plan.md) | Design decisions, threat model and leakage policy |

<details>
<summary><b>Repository map</b></summary>

<br>

| Path | Purpose |
|---|---|
| `src/cityops/ingest.py` | Monthly backfill and incremental pulls, manifests, count reconciliation, stops on schema drift |
| `src/cityops/silver.py`, `taxonomy.csv` | De-duplication, UTC durations, `duration_quality` flags, category mapping |
| `src/cityops/features.py` | Point-in-time features: 30-day backlog, 7-day volume |
| `src/cityops/metrics.py` | The allow-listed, parameterized queries behind every figure |
| `src/cityops/baselines.py`, `duration.py` | Routing and duration baselines; duration and risk models |
| `src/cityops/anomaly.py` | Duplicates, weekly EWMA hotspots, spike-injection test |
| `src/cityops/priority.py`, `workflow.py` | P1/P2/P3 tiers with reasons; ticket states and audit log (SQLite) |
| `src/cityops/sim.py` | Queue replay: arrival order, tiers, earliest deadline |
| `src/cityops/assistant.py`, `summary.py` | Question to one metric function; weekly briefing with a number check |
| `src/cityops/rag.py`, `llm.py` | Cited report search; Gemini client with retries and a disk cache |
| `src/cityops/textclf.py` | Synthetic complaint text and the text classifier |
| `src/cityops/api.py`, `web/` | FastAPI service and the web app it serves |
| `src/cityops/export_demo.py`, `demo/` | Static demo |
| `evals/`, `reports/`, `tests/` | Test sets, evaluation outputs, unit tests |
| `video/`, `docs/readme/` | Source of the videos and of this page's images |

</details>

## Limits

- It has no connection to NYC systems and no user accounts. Names in the audit log are typed by hand.
- Deadlines are simulated: the 90th percentile of past durations for that kind of request, not an official target.
- Simulation results are not real-world outcomes.
- More complaints can mean more reporting, not more problems.

<br>

<img src="docs/readme/strip-parking.svg" width="100%" alt="">

<div align="center">
<sub>The strips on this page are data: 58 months of requests, January 2022 to October 2026, stronger colour for more. In order: heat and hot water, noise, water and sewer, snow and ice, trees, parking.<br>Data: <a href="https://data.cityofnewyork.us/d/erm2-nwe9">NYC Open Data, 311 Service Requests</a>, under its terms of use. Map: OpenFreeMap © OpenMapTiles, data from OpenStreetMap.</sub>
</div>
