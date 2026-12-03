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
