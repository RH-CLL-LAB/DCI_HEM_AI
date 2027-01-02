# DALY-CARE Atlas I25

**For a fresh run inside DALY-CARE use the [field package](field/README.md).**
Build the source ZIP on the development workstation. Run the preflight and collection scripts from its extracted root in RStudio. The field package has a separate session check, fresh collection path, integrated researcher view and local diagnostics.

## R1 offline rehearsal

The R1 rehearsal below is for offline testing. Live collection is disabled in this rehearsal. The adjacent I24 project remains separate. This folder contains the I25 changes, test fixtures and tooling. It contains no collected run, review response, expanded reference bundle, credentials or deployment approval.

The 73-source entry point stops before a real connection or preflight probe. The new collectors accept only the fixed fictional inputs. Changing an environment setting cannot turn them into a live collector. A live adapter would require approved source identities, event clocks, complete rosters, unit contracts, terminology rights, disclosure rules and review of earlier releases.

## Assemble the source tree

Keep this folder next to its existing I24 runner in the checkout. Use Python 3.10 or later. Run the following in the directory containing this README.

~~~sh
python prepare.py
cd .local/runner-r1
Rscript --vanilla scripts/run_source_tests.R
~~~

The offline assembler writes a fresh local tree using the exact paths and SHA-256 digests in [source-files.json](source-files.json). It takes the I25 changes from [runner-r1](runner-r1) and the unchanged dependencies from the adjacent I24 checkout. It recognises either repository layout, accounts for Git line endings, rejects modified inputs and refuses to replace an existing tree. It never searches run directories. The assembled tree and generated outputs are ignored by Git.

Use a provisioned R environment with the packages listed in the assembled DESCRIPTION, plus fs and the runner test dependencies. Open the assembled directory in RStudio and source `RUN_I25_PILOT.R` for the standalone fictional exercise. The pilot writes to the separate local `pilot-runs-r1` folder. Definitions await a passing quality sample. The counts and measurements use independent fictional cases. The review forms stay outside the reader.

## Scope of verification

The source-only suite runs 26 standalone regression programs plus an explicit missing-evidence test. The additional test checks absent and incomplete terminology packs, missing quality evidence and independent manifest and CSV controls. The original full suite in `scripts/run_tests.R` remains strict. Six programs depend on separately governed inventories or review records. Reference, readiness, local evidence verification and full-suite entry points are expected to refuse missing inputs. Never replace their pins or use a fictional response as real evidence.

The optional legacy endpoint mapping file is also excluded from this test tree.

The [embedded PostgreSQL comparisons](sql-validation-r1/README.md) run in memory with fixed inputs. From `sql-validation-r1`, use the locked dependency and run `npm test` for the baseline, code and numerical checks. The separate `npm run test:reference` requires the appropriate locally authorised reference installation. No PostgreSQL server or live database is used.

## Four revised controls

| Area | Behaviour |
|---|---|
| D2 · Completeness | Check the expected population, event ownership, years and total counts independently. Hold incomplete or substituted inputs. Recompute distinct people and unions. |
| D7 · Distributions | Keep exact interpolated quartiles internal. Display person medians first and label the valid uncensored denominator and nearest-rank bands. The spread bounds apply only to the nearest-rank IQR. |
| D8 · Disclosure | Require permission for both visible and inferable information, including totals recovered by summing bands or counting rows. Check all periods, contributions, exclusions and complements together. Invalid thresholds withhold output. |
| D10 · Review | Sample up to five eligible mappings and five exception groups per round. Keep unsampled classes pending, preserve failed reviews and reject substituted history or a different draw. |

The pilot writer also rejects any change in its fixed aggregate family across builds. A real release would still require an independent, cumulative comparison against related releases and a documented disclosure decision.

See the [measurement guide](runner-r1/docs/I25-measurements.md), [curation guide](runner-r1/docs/I25-curation.md) and [workstation tool notes](tools/README.md). Treat references to local evidence, historical outputs and private quality records in the source as external dependencies. Keep such materials outside Git.
