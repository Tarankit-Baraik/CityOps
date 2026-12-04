# Data semantics

What the numbers in CityOps AI mean, what they do not mean, and which fields a model may use. This is the
reference for anyone reading a figure on the site or adding a feature. Figures below are from snapshot
`3b62c4555c3e` (16,846,374 requests created 2022-01-01 to 2026-10-31, last upstream update 2026-11-26).

## 1. Source

**NYC Open Data, 311 Service Requests from 2020 to Present** (dataset `erm2-nwe9`, updated daily).

- It covers only requests that 311 can direct to a specific agency: not every call to 311, and not every
  problem in the city.
- The publisher states that it contains no requester personal data. Addresses, coordinates and free text are
  still handled with care (section 6).
- Field values change after a request is created (status, closed date, sometimes the problem type). Every
  experiment therefore runs on a pinned snapshot, identified by `snapshot_id`: a hash of the raw files'
  checksums. The same raw files always give the same id.

## 2. A complaint is not a problem

- **One problem can draw many complaints.** A broken streetlight on a busy avenue may be reported dozens of
  times. Counts on every page are complaint counts. Hotspots de-duplicate first (same problem type within
  about 11 m and 3 days of an earlier request), but most other figures do not.
- **Reporting is uneven.** Who calls 311, and how often, varies by neighbourhood, language, housing tenure and
  trust in government. A high count shows where people report, not necessarily where problems are worst. Compare
  an area with its own past before comparing it with another area.

## 3. "Closed" is not "resolved"

`status` at snapshot time:

| Status | Requests | Share |
|---|---:|---:|
| Closed | 16,514,907 | 98.0% |
| In Progress | 217,016 | 1.3% |
| Open | 61,247 | 0.4% |
| Pending | 27,142 | 0.2% |
| Assigned | 20,988 | 0.1% |
| Started | 2,312 | <0.1% |
| (missing) | 2,762 | <0.1% |

Agencies close requests for many reasons besides a fix: a duplicate, no access to the location, the condition
not found, no action needed, or a referral to another agency. The reason sits in `resolution_description`,
which CityOps keeps out of models and the product (section 5). A closure time therefore measures when an
agency finished handling a request, not when the problem went away.

## 4. Durations

### 4.1 Three kinds of duration, always labelled separately

| Concept | Source | Label in the product |
|---|---|---|
| Official target | Published agency documents (Mayor's Management Report) | "Published target", only where one exists |
| Historical expected duration | P50 / P75 / P90 of valid closed durations, trailing 12 months, per segment | "Historical benchmark" |
| Assumed deadline | The segment's P90 historical duration | "Simulated SLA (assumption)" |

Official targets are often not comparable with 311 closure times. Example: the MMR pothole measure is the
average days to close a pothole *work order* with at least one repair, including potholes crews find
themselves. That is a different unit from a 311 service request. A request is never called "late" except
against a labelled simulated SLA.

### 4.2 Timestamps

Source timestamps are New York local time with no time-zone marker. Silver keeps the local value
(`created_local`, `closed_local`) and a UTC copy (`created_utc`, `closed_utc`). Durations use the UTC copies,
so a request open across a daylight-saving change is not off by an hour.

### 4.3 Duration quality flags

Every request carries one `duration_quality` flag. Only `valid` rows feed benchmarks, resolution-time figures
and duration models.

| Flag | Rule | Share |
|---|---|---:|
| `valid` | none of the rules below | 92.55% |
| `date_only` | closed exactly at 00:00:00, by an agency that closes at least half its requests at midnight (it records dates, not times; DOB about 89%) | 2.61% |
| `open` | no closed date at snapshot time | 2.04% |
| `zero` | closed the same second it was created | 2.01% |
| `midnight_bulk` | closed exactly at 00:00:00 by any other agency (batch closure signature) | 0.69% |
| `negative` | closed before it was created | 0.09% |
| `sentinel` | closed before 2020, or after the snapshot's last update (placeholder dates such as 1900 or 2099) | <0.01% |

`created_midnight` (0.09% of requests) flags a creation time of exactly 00:00:00, a sign of back-filled
records. It is reported, not excluded.

Consequences: an agency with many `date_only` or `midnight_bulk` rows has resolution figures built on fewer
requests, and the Data quality page shows how many. Excluding `open` rows makes plain averages look faster
than reality; the breach-risk model handles this by counting open requests older than their simulated SLA as
breaches.

## 5. Field eligibility

The prediction point is the moment a request is created. A model may only use what was known then.

| Class | Fields |
|---|---|
| Intake-time features | `complaint_type`, `descriptor`, `descriptor_2`, `location_type`, `borough`, `community_board`, `council_district`, `police_precinct`, `incident_zip`, `open_data_channel_type`; hour, weekday, month derived from `created_date`; coarse location |
| Point-in-time aggregates | open requests for the same agency and borough at creation (capped at 30 days of age); requests of the same problem type in the same community board over the previous 7 days |
| Targets | `agency` (routing); `closed_date - created_date` (duration); duration above the simulated SLA (breach risk) |
| Forbidden as features | `closed_date`, `status`, `resolution_description`, `resolution_action_updated_date`, `due_date`, `:updated_at`, `agency` / `agency_name` when agency is the target, and any aggregate that uses data created after the request |
| Kept out of the product | `incident_address`, `bbl`, exact coordinates (the map shows ~1 km cells with at least 10 requests), `resolution_description` text |

Tests fail the build if a forbidden field enters a feature matrix, or if adding later rows changes an earlier
row's features. Routing suggestions for replayed tickets use only history before each ticket's creation.

## 6. Normalisation (silver layer)

- **Deduplication:** raw files are append-only; the row with the latest `:updated_at` wins for each
  `unique_key`. A build fails if the silver row count differs from the number of distinct raw keys.
- **Missing values:** empty strings, `N/A`, `NA` and `Unspecified` become NULL.
- **Codes:** borough and channel are upper-cased. Channel values: `ONLINE` 44%, `PHONE` 27%, `MOBILE` 21%,
  `UNKNOWN` 8%, `OTHER` <0.1%.
- **Categories:** `src/cityops/taxonomy.csv` maps 141 (agency, problem type) pairs, matched case-insensitively,
  to 22 canonical categories. Unmapped pairs become `other` (0.16% of requests).
- **Location:** 1.7% of requests have no coordinates and 0.1% no borough. They count in totals and appear as
  "Not recorded" in tables, but not on the map.
- Street names are not standardised: their value is low for these analyses.

## 7. Where each figure comes from

| Figure | Definition |
|---|---|
| Requests | Count of silver rows in the period, by `created_local` (start inclusive, end exclusive) |
| Backlog / open requests | Created before the snapshot end and not closed by then |
| Median age | Median hours since creation of the open requests, in days |
| P50 / P90 | Quantiles of `valid` durations only |
| Open past simulated SLA | Open requests older than their segment's P90 (trailing 12 months, segments with at least 30 valid closures) |
| Hotspot | A community board × category week whose de-duplicated count is far above an exponentially weighted average of earlier weeks; alerts start at a score of 4.1 (1% false alarms on clean weeks in testing) |
| Map cell | ~1 km square (0.009° latitude × 0.0119° longitude); cells under 10 requests are hidden |

Every figure is computed by `src/cityops/metrics.py`, which accepts only allow-listed column names and binds
every value as a query parameter.
