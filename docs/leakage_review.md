# Leakage and evaluation review

Answers to the 11 questions in section 8.4 of the [project plan](../first_master_cityops_plan.md), reviewed 23 December
2026 on snapshot `3b62c4555c3e` and measured again on 24 December, after each problem name got one spelling. Measured
figures come from `reports/leakage_review.json`; rebuild it with `python evals/run_extra.py leakage` (2 to 5 minutes). Repeat the review before publishing a new model.

**Result:** no feature uses the future. One evaluation shortcut was found (question 4). It does not change any
conclusion.

| # | Question | Answer |
|---|---|---|
| 1 | What decision does the model support? | **Routing:** which agency a dispatcher should send a request to. **Duration and breach risk:** which open requests to handle first. **Text classifier:** which problem type a written complaint describes. **Hotspots:** which community boards to look at this week. A person makes every decision. |
| 2 | When would it run? | At the moment a request is created. Hotspots run once a week, on complete weeks. |
| 3 | Which fields are known then? | The intake fields in [data semantics, section 5](data_semantics.md#5-field-eligibility), plus two counts built only from earlier events. **Limit:** the source keeps only the latest value of each field, not the value at intake. For 11,192 requests from 31 October 2026, compared again on 23 December, agency never changed, problem type and detail changed in 0.5% and location type in 0.5%. Edits made before the snapshot (26 November) cannot be seen. |
| 4 | Is the target derived from a later event? | Yes, by design: the closing time. It is never a feature. **Found:** 1.8% of training closures (13.5% for December 2024) happened after the training cutoff, so the published 2025 test used labels that did not exist yet on 1 January 2025. See the table below. |
| 5 | Does any feature contain a transformed target? | No. Tests check the feature list against the forbidden fields, that later requests do not change earlier features, and that a request's own outcome does not change its own features. |
| 6 | Are duplicates and linked records separated across splits? | Each `unique_key` is in one split only. Repeat complaints about the same problem can fall on both sides of a cutoff: 13,462 of 3,655,759 test requests (0.37%) follow a training request within 11 m and 3 days. Too few to matter, so they stay. |
| 7 | Is the split chronological? | Yes: train 2022–2023, validate 2024, test 2025. The code refuses windows that overlap or run backwards. |
| 8 | Was preprocessing fitted on training data only? | Yes. Category encoders and text vectorizers sit inside the model pipeline, and segment medians and P90s use the training window. The rule that marks an agency as recording dates only looks at all years; on training data alone it picks the same agency (DOB). |
| 9 | Is the test set untouched by tuning? | **Duration, routing:** yes, tested once on 2025. The later per-agency check read the 2025 test set and changed nothing. **Report search:** the 128 held-out questions were never tuned on; the first 54 were, and are labelled in-sample. **Assistant:** the first 50 questions are in-sample for the keyword rules; the 32 added later are not. **Text classifier:** the 186 hand-written complaints share no text with the training data, but four training variants were compared on them, so read that table as description, not selection. **Hotspots: no.** The alert threshold (4.115) was set on the same period it is reported on. Set on 2024 instead, it would be 3.819 and give 1.2% false alarms from 2025 on, against the 1% target. |
| 10 | Does the benchmark resemble real use? | **Routing:** partly. It starts from the official problem type and detail, which are most of the answer. **Text classifier:** weakly. It trains on synthetic text, and 7 of 40 classes have no test rows. **Duration:** yes, all agencies with usable closing times over a full later year, but not DOB, which records dates only. **Queue simulation:** no; it is a what-if with stated assumptions. |
| 11 | Are drift and label quality documented? | Yes. Label quality is in [data semantics, section 4.3](data_semantics.md#43-duration-quality-flags). Drift is measured below. |

## Question 4: training only on what was known at the cutoff

The model was refitted with every closure after 31 December 2024 hidden, as if training on 1 January 2025. Lower is
better except for AUC. All rows are tested on requests from 2025.

| Training labels | Duration error, model / baseline | Breach risk Brier, model / baseline | Breach risk AUC, model / baseline |
|---|---|---|---|
| Published | 0.748 / 0.784 | 0.1072 / 0.1092 | 0.706 / 0.483 |
| Known at the cutoff | 0.751 / 0.784 | 0.1087 / 0.1120 | 0.702 / 0.466 |
| Known at the cutoff, deadlines too | 0.751 / 0.789 | 0.1100 / 0.1137 | 0.711 / 0.490 |

The model beats its baseline every time and by about the same margin. The published figures stay as they are, because
the baseline had the same advantage. Quote the second row if you need a strict as-of figure. The model in the app is not
affected: by the time it scores a new request, those closures are known.

## Question 11: drift

The same saved model (trained to the end of 2024), on up to 200,000 requests per half-year:

| Requests created | Duration error, model / baseline | Actual breach rate | Brier, model / baseline | AUC | Calibration error |
|---|---|---:|---|---:|---:|
| Jan–Jun 2025 | 0.787 / 0.816 | 13.6% | 0.1162 / 0.1170 | 0.705 | 0.032 |
| Jul–Dec 2025 | 0.710 / 0.752 | 11.2% | 0.0983 / 0.1012 | 0.708 | 0.022 |
| Jan–Jun 2026 | 0.786 / 0.847 | 15.6% | 0.1286 / 0.1359 | 0.669 | 0.040 |

- Breach-risk ranking weakens in 2026 and calibration is worse. Retrain before relying on it for current requests.
- In the first half of 2025 the breach-risk Brier score was only just better than the baseline's.
- **Names change too.** At the start of December 2026 HPD changed the letter case of its problem types, for example
  `HEAT/HOT WATER` to `Heat/Hot Water`. The snapshot ends before that. The silver table now gives each name one spelling
  (from `taxonomy.csv`), HPD details go back to capitals and lookups ignore letter case. Test on 70,772 real HPD
  requests from December, with August to October 2026 as history: suggested agency HPD went from 0% to 100%, and a
  deadline estimate was available for 100% instead of 0%.
- The spelling is chosen from the name alone, not the agency. Before, capital letters gave away the agency for two
  names that HPD and DOB share (elevator and plumbing). Routing now separates them by the detail field, which is known
  at intake.
