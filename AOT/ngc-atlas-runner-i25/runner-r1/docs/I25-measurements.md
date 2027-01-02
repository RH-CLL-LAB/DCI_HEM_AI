# I25 fictional measurement pilot

Run these checks in a fresh R session from the runner directory. The collector
uses base R and stats. It accepts only the fixed fictional snapshots for
the signed and unsigned streams. It has no database connection or export step.

~~~r
source("R/i25_terminology.R")
source("R/i25_measurements.R")
pilot <- i25_measurement_pilot()
pilot$internal
pilot$researcher$status
screened <- i25_measurement_pilot(i25_measurement_pilot_release("joint"))
screened$researcher
~~~

The default researcher result is withheld, with empty tables. Only the
researcher component is designed for a synthetic display. Keep the collector
return object, exact internal results and unscreened band counts local.
The demonstration grants no permission to collect or release real results.

## What contributes to each distribution

Eighty fictional people give one result of 10 each. Twenty other people give
ten results each, five per year. Their fictional stored value of 390 converts
to 40 using 0.1 times the stored result plus 1. This conversion precedes all
medians, quartiles and band assignments.

| Period | Observation | N | Q1 | Median | Q3 | IQR |
|---|---|---:|---:|---:|---:|---:|
| Overall | Median per person | 100 | 10 | 10 | 10 | 0 |
| Overall | Reading | 280 | 10 | 40 | 40 | 30 |
| Each of 2023 and 2024 | Median per person | 60 | 10 | 10 | 40 | 30 |
| Each of 2023 and 2024 | Reading | 140 | 10 | 40 | 40 | 30 |

The overall median for each person is recalculated from all their valid
readings. Annual person counts overlap. A person with no valid result in
a period contributes no median. The reading distribution gives more weight
to people with many readings. Internal quartiles use R type 7 interpolation
and IQR is Q3 minus Q1. Counts for total, converted and excluded readings
describe the underlying events on both rows. Only the basis-specific N
switches from valid readings to people with a valid reading.

## Eligibility and disclosure checks

For fault injection use i25_measurement_fixture() and pass its events and
rules to i25_collect_measurements(events, rules, release = NULL). The signed
contract allows negative values. The separate unsigned fixture uses
i25_measurement_fixture(signed = FALSE). The collector rejects unknown or
changed contracts, columns, sources, source codes, descriptors, samples,
methods, contexts, unit versions and ambiguous event identities. It requires
a reviewed fictional person key and one unambiguous event per person and
UTC second. The event instant determines both the local calendar year and
the applicable validity window in Europe/Copenhagen. Only the two fictional
calendar years of the pilot qualify. Different measurement contexts require
separate reviewed contracts.

The expected years, identities, event times and annual totals are independent
of the event input. Each year must account for 140 events and 60 people.
Overall the roster covers 280 events and 100 people. A missing year fails
the entire collection even for an overall-only request. A complete year
without usable readings retains its private exclusion partition. Its
distribution is withheld. The unsigned stream has a separate disjoint
roster for testing cross-source eligibility.

Each stream in `i25_measurement_collection()` must contain exactly one
`events` table and one `rules` object. The order of these names is immaterial.
Partial names, duplicate entries and extra entries leave the stream unverified.
Each event column must be a plain vector with one element per row. A single
shared person across two completed streams withholds both researcher views.
An unresolved or denied member also blocks the full selected family.
The pilot does not check other datasets or prior releases for overlap.

Missing results, explicit numeric sentinels, numeric censoring bounds and
invalid results are counted separately and excluded. No value is imputed.
Text longer than 128 bytes after trimming is invalid even when it spells
a sentinel. Native numeric values bypass text formatting entirely.
Results are converted on their original scale without pre-rounding.
Person medians use binary64 arithmetic before band assignment. For example,
the middle of readings 19.999999999999996 and 20 rounds to 20 in this
representation, so the person contributes to B3.
If a nonempty distribution has a quartile or IQR outside the finite numeric
range, the stream is ineligible. An open band edge in a screened table
remains a separate indication of a deliberately unbounded interval.

An explicit fictional release requests overall, calendar_year or joint.
The effective cell threshold is at least five and honours higher requested
and DALYCARE_MIN_CELL_COUNT thresholds. Supply the environment threshold
as plain positive decimal text of at least one. Fractions round up.
An unset variable defaults to five. Malformed values, including hexadecimal
or scientific notation, withhold the researcher view. The release itself
must be the plain list returned by `i25_measurement_pilot_release()` with
a scalar period selector and a whole-number minimum of at least five.
The selector controls presentation. Both period permissions are required,
because summing annual reading bands reconstructs overall counts. Band sums
also reveal the denominators. Each implied count needs its own permission.
Decimal settings use at most 128 ASCII bytes. Any positive fractional part
raises the minimum, even below floating-point precision.
Each period and basis must have
at least 20 valid people and two occupied bands. Every positive band count
and complement must meet the threshold in both people and observations.
The collector also groups people by their complete pattern of band,
conversion-by-band and exclusion counts across both bases and every period. A group smaller than
the threshold withholds the entire result, even for a request for one slice.
This intentionally conservative rule covers combinations within this
fixture. It does not adjudicate comparisons across separate datasets,
historical releases or external publications.

## Reading the nearest-rank bands

The pilot-3 catalogue and both measurement CSVs describe valid, uncensored
results only (`result_scope=valid_uncensored`). A change in the reporting
limit can change which readings qualify. For each period, the first basis
is `person_median` with denominator `people_with_valid_readings`. The second
is `reading` with denominator `valid_readings`. Each `denominator_n` is the
sum of the screened band counts for its own period and basis.

The displayed method is `nearest_rank_ceiling_np`. For each of 0.25, 0.50
and 0.75 use the band containing rank `ceiling(N * p)`. Bands include their
lower edge and exclude their upper edge. The `nearest_rank_iqr_lower` and
`nearest_rank_iqr_upper` columns bound only the spread between those ranks
at 0.75 and 0.25. The lower bound is the Q3 band's lower edge minus the Q1
band's upper edge, floored at zero. The upper bound is the Q3 band's upper
edge minus the Q1 band's lower edge. Blank outer edges and upper bounds in
CSV mean open tails. The reader marks them as open.

**These bounds do not bound the interpolated type 7 IQR.** In a fictional
year with five zeros and fifteen readings of 92, ranks 5 and 15 fall in B2
and B4. Their spread has a lower bound of 30 and an open upper bound. The
internal type 7 quartiles are 69 and 92, giving an IQR of 23. The screened
tables omit exact quartiles, raw events, identifiers and exclusion counts.

Run the standalone checks with the following command.

~~~text
Rscript --vanilla tests/test-i25-measurements.R
Rscript --vanilla tests/test-i25-nearest-rank.R
~~~

When Python with SQLite window functions is available, the test independently
generates the fictional data in memory with SQL and compares six sets of
aggregate counts, quartiles, IQRs and occupied band totals to the R output.
It does not test a live database dialect, approval system or broader release.
