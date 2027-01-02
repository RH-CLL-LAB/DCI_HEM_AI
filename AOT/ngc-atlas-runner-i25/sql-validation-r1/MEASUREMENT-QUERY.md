# I25 measurement query rehearsal

From `sql-validation-r1`, run the following command using the existing Node.js installation, local PGlite package and R runtime.

```powershell
node validate-measurement.mjs
```

[The harness](validate-measurement.mjs) creates a disposable in-memory PostgreSQL database. The [baseline](baseline.sql) and [additional cases](measurement-cases.sql) build fictional tables locally. No connection string, external dataset, event transfer, real identifier or exported results are used. [R checks](measurement-cases.R) use the strict collector for snapshots and the internal arithmetic primitives for small, independently constructed numerical probes and emit a fixed aggregate schema to the comparison process.

## Aggregate contract

[The single read-only statement](measurement-query.sql) binds one array of fictional stream selectors. All inputs use the session's temporary schema. The harness verifies a read-only transaction before passing any selector. Only the fixture setup writes temporary tables.

1. Require one authorized, complete policy per requested stream with a reviewed person key, a declared event count, the pinned calendar zone and the expected signed or unsigned contract. Require the exact unit pair, reviewed scales, offsets, versions and windows, even for an unused unit.

   The fixed snapshot additionally requires the exact event, person and time roster, including 140 events per expected year. Renaming a truncated or complete snapshot cannot convert it to a numerical probe. Tiny probes have a separate contract and an independently frozen identity table. Their arithmetic results do not establish completeness of any source.
2. Check every source, code, specimen, descriptor, method, context and version. Validate UTC seconds and reject duplicate event IDs or duplicate person/time pairs. An exception invalidates the entire stream.
3. Classify stored result text before aggregation. Text exceeding 128 bytes after trimming counts as invalid even if the spelling would otherwise identify a sentinel. Numeric overflow, underflow, unrecognized grammar, invalid unsigned values, missing tokens, censoring and sentinel values do not contribute readings. Convert eligible readings before assigning bands or computing medians.
4. Calculate each person's median separately over all valid readings and within each Copenhagen calendar year. For even samples, halve each of the two middle readings before adding in binary64. Both the reading and person distributions use type 7 quartiles. The SQL rank calculation is independent of PostgreSQL continuous percentiles in the baseline. Decimal arithmetic is used only to check for possible IQR overflow.
5. Emit four band rows per period and basis. The period totals and quartiles repeat on those rows. Sum only the band observation counts within that group. A person can contribute to multiple reading bands. An ineligible stream emits only its selector and status, with all aggregate fields null. An eligible period without valid readings retains its exclusion counts and null quartiles.

## Verification and limits

The rehearsal compared 363 rows from 53 cases to R. Seven more cases exercise SQL authorization and inventory gates. The 60 cases yielded 328 internal summary rows across 18 arithmetic cases and 42 withheld status rows. An independent comparison against the baseline covered 206 rows across 17 streams. Counts, statuses and keys must match exactly. Quartiles and IQRs allow a tolerance of `1e-12 * max(1, |expected|, |actual|)` for arithmetic differences. The negative control substitutes the lower middle rank for the person median and must be detected.

Two explicit boundary checks supplement the numeric tolerance. The median of 19.999999999999996 and 20 must equal exactly 20 and land in B3. Sentinel spellings of 128, 129 and 134 bytes after trimming must yield one sentinel and two invalid results. Both checks run for the overall and calendar-year rows in each engine.

This is an internal synthetic comparison. Exact figures and band counts have no researcher release authority. A real adapter still requires approval of field roles, complete source inventories, keys, unit evidence and disclosure policy. A row-count check cannot establish input identity or detect equal-sized substitutions. The query requires PostgreSQL support for `pg_input_is_valid` and an `extra_float_digits` setting of at least one. Further work needs to test floating-point rounding near new unit thresholds and extreme ranges on the target server. No production query plan, permissions, timeouts, memory budget or server version were assessed. No clinical or live connection is enabled.
