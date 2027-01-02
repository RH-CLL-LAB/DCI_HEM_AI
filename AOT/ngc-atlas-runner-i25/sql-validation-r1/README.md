# I25 synthetic PostgreSQL comparison

The original comparison below now has three companion checks. Run them from this directory using the already installed local engine. The harnesses use only fictional rows and pinned public definitions. Each query depends on a controlled in-memory session. No production connector or unreviewed configuration is accepted.

| Command | Scope |
|---|---|
| `node validate-reference.mjs` | [Exact reference join](reference-query.sql) against the full project pack. The harness verifies the manifest, decision, CSV, interval structure and receipt. Invalid requests yield no definition. |
| `node validate-codes.mjs` | [Screened counts](code-query.sql) for the two typed F-LAB fixtures, including overlap, direct person unions and withheld projections. |
| `node validate-measurement.mjs` | [Internal measurement aggregates](MEASUREMENT-QUERY.md), versioned unit checks, weighting, band boundaries and exclusions. |

See the [local readiness record](../README.md) for what remains open.

## Original baseline

**Result** — All 294 rows matched across 2,250 fields. The negative control also passed. All inputs are fictional.

## Reproduce

Run from this directory with Node.js and Rscript. R needs the runner packages digest and jsonlite. Set R_LIBS_USER for a custom library location. The tested versions were Node.js 24.11.1, R 4.3.1 and @electric-sql/pglite 0.6.4, which reports PostgreSQL 19.0 on wasm32. Set the RSCRIPT environment variable to an executable path if needed. The harness also checks the tested Windows R installation path, then PATH.

```sh
npm test
```

The source suite uses the locked local dependency. Install it once in this folder during authorised environment setup. The reference check additionally needs separately supplied terminology packs.

```sh
npm ci --ignore-scripts --no-audit --no-fund --cache=./.npm-cache
```

A missing R runtime, incomplete comparison, mismatched field or failed negative control exits with a nonzero status. The engine is in memory. The test starts no server, uses no connection string and exports no event rows.

## What passed

`baseline.sql` constructs fictional inputs independently in PostgreSQL. `runner-fixtures.R` runs the actual R collectors on their fixtures and variations. `validate.mjs` compares keyed summary rows and fixed expectations. The comparison covers nine code totals, 18 coverage rows, 17 eligibility decisions, 50 distribution rows and 200 band counts.

* The two codes contribute 600 and 400 records from 100 and 250 people. Fifty people occur under both codes. The union is 1,000 records and 300 people. A second fictional source and an input with excluded codes also retain their full denominators.
* PostgreSQL continuous percentiles match R type 7 quartiles. Person weighting uses one median per person, recomputed from all converted readings in the relevant period. The pooled test gives a median of 10 even though averaging annual medians would give 25.
* The tests cover signed identity and affine conversion, mixed units, raw sentinels, missing and censored values, invalid tokens, unsigned rules, no eligible readings, fractional interpolation, unequal repeat counts, four bands and the Copenhagen New Year boundary.
* The six rejection cases cover unknown units, wrong versions, dates outside validity, duplicate event keys, duplicate person/time pairs and an unreviewed conversion. A deliberately omitted offset changes a signed value from −10 to −11. The comparison detects the error and rolls back that temporary change.

| Pilot period | Weighting | N | Q1 | Median | Q3 | IQR |
| --- | --- | --- | --- | --- | --- | --- |
| Overall | Readings | 280 | 10 | 40 | 40 | 30 |
| Overall | Person medians | 100 | 10 | 10 | 10 | 0 |
| 2023 and 2024, each year | Readings | 140 | 10 | 40 | 40 | 30 |
| 2023 and 2024, each year | Person medians | 60 | 10 | 10 | 40 | 30 |

## Scope and limits

The code harness loads the complete fictional reference fixture, checks its pinned revision using the runner's authority and hash helpers and runs the code collector including its count and overlap logic. The measurement collector validates complete snapshots. Tiny numerical tests use its internal math primitives in isolation. Exact measurements and residual code counts are checked as internal synthetic aggregates. Researcher measurement output stays withheld.

These tests establish agreement on the specified fixtures only. They do not validate registry authority, live source bindings, operational SQL, a server deployment, disclosure safety, clinical meaning, all numeric formats or performance at scale. No live NGC access or transfer occurred.

The collector modules were `../runner-r1/R/i25_codes.R` and `../runner-r1/R/i25_measurements.R`. The fixture helpers come from `i25_terminology.R` and `i25_review_fixture.R`. The existing synthetic tests under `../runner-r1/tests/` informed case selection. The comparison runs independently of the SQLite checks.
