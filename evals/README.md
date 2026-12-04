# Hand-written complaint test set

`handwritten_complaints.csv` is the **only trusted test set** for the text classifier. The training text is
synthetic (templates and Gemini), so scores on synthetic text are inflated.

## Rules

- Write every row yourself. Do not generate, paraphrase or "improve" rows with any LLM (including Gemini or
  Claude), or the set stops measuring anything.
- Do not send this file to Gemini. It never leaves your machine.
- Aim for 150–200 rows, spread across the classes in `data/synthetic/classes.json` (run
  `python -m cityops.textclf classes` first).
- `complaint_type` must match a class name exactly (e.g. `Noise - Residential`, `HEAT/HOT WATER`).
  Rows with other labels are counted as out of scope.
- Write like real residents: short, misspelled, angry, vague, mixed issues.
- Include at least 10 rows for each boundary pair, because these decide the agency:
  - Noise: `Noise - Residential` / `Noise - Street/Sidewalk` (NYPD) vs `Noise` (DEP: construction, AC units, alarms)
  - Water: `WATER LEAK` (HPD, inside a building) vs `Water System` (DEP, street / hydrant / main)
  - Dumping: `Illegal Dumping` (DSNY) vs `Dirty Condition` (DSNY) vs `Missed Collection` (DSNY)
  - Homeless: `Encampment` (NYPD/DHS split) vs `Homeless Person Assistance` (DHS)
  - Street: `Street Condition` vs `Sidewalk Condition` (DOT) vs `Sewer` (DEP)
  - Trees/parks: `Damaged Tree` vs `New Tree Request` vs `Maintenance or Facility` (DPR)
- No real names, phone numbers or addresses.
- Freeze it before tuning. If you change it later, note the date and why in the `notes` column.

## Columns

`text,complaint_type,notes`

# RAG retrieval questions

`rag_questions.jsonl` measures retrieval over the indexed Mayor's Management Report (`python -m cityops.rag eval`).
Write ~40 questions yourself after reading the PDF, one JSON object per line:

```json
{"question": "What share of potholes were repaired within 15 days?", "doc": "2026_mmr.pdf", "pages": [123]}
{"question": "Who won the 2025 World Series?", "doc": "2026_mmr.pdf", "pages": []}
```

`pages` lists every page that answers the question (1-based, as the PDF viewer shows). An empty list marks an
out-of-scope question that must retrieve nothing. Include ~8 out-of-scope questions.

To fill `pages`, list the pages that contain every phrase you give (case and line breaks ignored), then paste the
array:

```powershell
.venv\Scripts\python -m cityops.rag pages "Broken and inoperative hydrants" "Fiscal 2026"
```

`rag.MIN_SCORE` (0.50) and `rag.DENSE_WEIGHT` (0.7) were set on the first 54 questions (27 Nov 2026). Questions
added after them are a held-out check: do not change either value because of them.

# RAG held-out set

`rag_heldout.jsonl` holds 128 questions over `2026_mmr.pdf` and is a **test set only**: never tune `MIN_SCORE`,
`DENSE_WEIGHT`, the answer prompt or the chunking on it. Run it with:

```powershell
.venv\Scripts\python -m cityops.rag eval --set heldout --answers extractive gemini
```

- **Provenance:** the owner had an LLM draft the questions and labels from the public PDF (4 Dec 2026). Because an LLM
  wrote them, every label was checked against the PDF text before use: 121 of 128 rows have all their numbers on the
  cited pages, and the other 7 add percent changes the LLM computed. Those go in `derived_numbers` and are never
  scored. `MMR059` was re-labelled as a false premise. `MMR095` now cites p.207 too, where its periods (2018-2022, 2019-2023) and the 12% rise are printed (checked 4 Dec 2026).
- **Not inflated by wording:** the median share of question words found on the gold page is 0.67, the same as the
  owner's own questions, and no question repeats a calibration question.
- **Fields:** `answerable`, `expected_behavior` (`answer`, `correct_false_premise`, `surface_source_conflict`,
  `abstain`, `ask_clarifying_question`), `pages` (gold evidence; for unanswerable rows, where the absence is shown),
  `facts` (report figures a right answer must show, each printed on a gold page), `ground_truth` (for reading only).
- **Scoring is deterministic, with no LLM judge:** retrieval hit@k and all_pages@5 on answerable rows; `fact_recall`
  = share of `facts` shown (extractive: the cited excerpts; gemini: the prose); refusals on unanswerable and
  ambiguous rows. Text-only answers (definitions, names) are scored on retrieval only.
- The 3-K enrollment conflict (`MMR037`, p.42: narrative 43,083 vs table 43,678) is in the source itself.

# Added 4 Dec 2026

- **`rag_heldout.jsonl` `MMR129`–`MMR170` (42 rows).** Written by an LLM (Claude) from pages that no earlier question
  cited: DOT, NYCEM, DOC, Parks, TLC, DOHMH, DFTA, DOE, libraries, CUNY, SBS, DVS, DEP, DOB, DDC, DCP, NYCHA, LPC and
  DCWP. Every number in `facts` was checked by script to be printed on a cited page. The split is 33 answer, 4 false
  premise, 4 abstain (one off-topic) and 1 ambiguous. Same rules as the rest of the file: test only, never tune on it.
  `python evals/run_extra.py rag-split` scores the first 128 rows and the added rows separately.
- **`assistant_golden.jsonl`, 32 rows with `"added": "2026-12-04"`.** Written after the keyword rules, so for the
  rules they are held-out (the first 50 are in-sample). `python evals/run_extra.py assistant --mode keyword` splits the
  scores.
- **`llm_complaints.csv` (117 rows), not trusted.** Written by an LLM and labelled by hand. It is kept out of
  `handwritten_complaints.csv` on purpose (see the rules above). It shows how much LLM-style text inflates scores
  (0.80 accuracy against 0.51 on the hand-written set) and lets you compare training variants. Score it with
  `python evals/run_extra.py textclf`.

Full walkthrough: [docs/GUIDE.md](../docs/GUIDE.md).
