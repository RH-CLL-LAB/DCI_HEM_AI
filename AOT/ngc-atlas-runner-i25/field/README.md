# I25 field build 1

Use this package for a fresh internal Atlas evaluation. The R1 pilot remains an independent fictional exercise. The existing I24 entry in the parent folder still runs I24. Run I25 from the extracted field ZIP.

## Build the source ZIP

From this directory on the development workstation, with Python 3.10 or later, choose a new output directory outside the checkout.

~~~sh
python -B build.py PATH_TO_NEW_DIRECTORY
~~~

The build reads named, pinned dependencies from the adjacent I24 project and I25 R1. It also reads the field launcher, session checks, reader assets and instructions here. It recognises either repository layout. There is no search for runs or local settings. The ZIP and its SHA-256 file are the only deliverables. The ZIP contains the R runtime, templates, standard project configuration and baseline dictionaries required for offline operation. Never add a run folder, review file, custom policy or credentials.

Follow [START-HERE.txt](START-HERE.txt) inside DALY-CARE. The entry uses an isolated R runtime and the existing authorised local access bridge. Preflight can probe that bridge. Collection rechecks the selected source map before the adapter is chosen. A report with no successfully profiled dataset is refused. The endpoint sub-study stays in planning mode. Pre-existing study archives are excluded. The field edition does not ship the experimental terminology pack. It uses the I25 screened reader, default NPU definitions and existing approved aggregate contracts. New event-level code frequencies, annual distributions and unit conversion are outside this edition.

## Troubleshooting

The console reports four stages separately. The source drawer on the home page links to the load report, fields and date coverage. Check codes and distributions opens a second page bound to the same run and build. A definition alone cannot establish that a code occurred. Registry summaries depend on local policy, verified units and eligible denominators.

Keep all results inside DALY-CARE. The short software-status object is constructed from a fixed vocabulary. It omits arbitrary exception text, locations, identifiers, times, source names, rows and counts. Check local rules before sharing even these status categories. When describing an interface issue, use fictional examples and say which action you tried, what you expected and what you saw. Never send the run, screenshots, logs or underlying data.

## Development checks

Use a separate clean process and a new ZIP extraction for each test. The tests use fictional inputs only. Never run these in a session with live access. From the extracted root, let DEV refer to the adjacent I24 source project in the primary development checkout. The tests stay outside the package.

~~~sh
Rscript --vanilla "$DEV/i25/field/tests/field.R" "$DEV" probe
Rscript --vanilla "$DEV/i25/field/tests/field.R" "$DEV" error
Rscript --vanilla "$DEV/i25/field/tests/field.R" "$DEV" partial
Rscript --vanilla "$DEV/i25/field/tests/field.R" "$DEV" full
Rscript --vanilla "$DEV/i25/field/tests/engine.R" .
Rscript --vanilla "$DEV/i25/field/tests/db.R" .
Rscript --vanilla "$DEV/i25/field/tests/startup.R"
~~~

From the primary development project run the following. Use a known fictional site only for I25_TEST_SITE.

~~~sh
Rscript --vanilla i25/field/tests/feedback.R
Rscript --vanilla i25/field/tests/origin.R
node --test i25/field/reader/field.test.cjs
I25_TEST_SITE=/path/to/fictional/site node --test i25/field/evidence/test-evidence.cjs
~~~
